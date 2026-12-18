from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from random import Random

from backend.db.models import Channel, Client, Device, Record, Session, Transaction
from backend.sim.clock import BASE_TIME

CITIES = ("Kinshasa", "Lubumbashi", "Goma", "Kisangani", "Bukavu", "Matadi", "Kolwezi")
CITY_COORDINATES = (
    (-4.325, 15.322), (-11.664, 27.479), (-1.679, 29.222), (0.516, 25.191),
    (-2.512, 28.860), (-5.817, 13.450), (-10.714, 25.466),
)
CHANNELS: tuple[Channel, ...] = ("ussd", "app", "web", "whatsapp", "agent")
LABELS = ("Facture d’eau", "Électricité", "Frais scolaires", "Transfert familial", "Achat")
SYNTHETIC_USD_RATES = {"USD": 1, "CDF": 1 / 2800, "EUR": 1.1}


class CashAgent(Record):
    agent_id: str
    city: str
    latitude: float
    longitude: float


@dataclass
class Population:
    clients: list[Client]
    devices: list[Device]
    agents: list[CashAgent]
    sessions: list[Session]
    transactions: list[Transaction]


def generate(seed: int = 42, *, client_count: int = 5000, transaction_count: int = 100_000) -> Population:
    if client_count < 1 or transaction_count < 0:
        raise ValueError("Taille de population invalide")
    rng = Random(seed)
    start = BASE_TIME - timedelta(days=30)
    clients, devices, agents, sessions, transactions = [], [], [], [], []

    for index in range(client_count):
        client_id = f"client-{index:05}"
        individual = index < round(client_count * 0.85)
        currency = rng.choices(
            ("USD", "CDF") if individual else ("USD", "CDF", "EUR"),
            weights=(4, 6) if individual else (6, 3, 1),
        )[0]
        opened = start - timedelta(days=rng.randint(1, 3000))
        clients.append(Client(
            client_id=client_id, kind="individual" if individual else "business",
            city=rng.choice(CITIES), currency=currency,
            monthly_income=round(rng.uniform(80, 2000 if individual else 30_000) / SYNTHETIC_USD_RATES[currency], 2),
            opened_at=opened, preferred_channel=rng.choice(CHANNELS),
            known_suppliers=[] if individual else [f"supplier-{rng.randrange(200):03}"],
        ))
        devices.append(Device(
            device_id=f"device-{index:05}", client_id=client_id,
            os=rng.choice(("Android", "iOS", "Desktop")), first_seen=opened,
            is_usual=True, remote_access_on=False, accessibility_on=False,
        ))

    for index in range(150):
        city_index = index % len(CITIES)
        latitude, longitude = CITY_COORDINATES[city_index]
        agents.append(CashAgent(
            agent_id=f"cash-{index:03}", city=CITIES[city_index],
            latitude=latitude + rng.uniform(-0.03, 0.03),
            longitude=longitude + rng.uniform(-0.03, 0.03),
        ))
    agents_by_city = {city: [agent for agent in agents if agent.city == city] for city in CITIES}

    for index in range(transaction_count):
        client_index = rng.randrange(client_count)
        client = clients[client_index]
        day = start + timedelta(days=index % 30)
        second = rng.randrange(86400) if rng.random() < 0.08 else rng.randrange(6 * 3600, 22 * 3600)
        ts = day + timedelta(seconds=second)
        session_id = f"session-{index:06}"
        channel = client.preferred_channel if rng.random() < 0.8 else rng.choice(CHANNELS)
        agent_id = rng.choice(agents_by_city[client.city]).agent_id if channel == "agent" else None
        label = "Retrait illicocash" if agent_id else rng.choice(LABELS)
        if not agent_id and day.day >= 27 and rng.random() < 0.14:
            label = "Salaire"
        amount = client.monthly_income if label == "Salaire" else client.monthly_income * rng.uniform(0.005, 0.18)
        sessions.append(Session(
            session_id=session_id, client_id=client.client_id,
            device_id=devices[client_index].device_id, ip=f"192.0.2.{index % 254 + 1}",
            location=client.city, started_at=ts - timedelta(seconds=rng.randint(10, 120)),
            token_hash=sha256(f"{seed}:{session_id}".encode()).hexdigest(), typing_ms=rng.randint(140, 600),
        ))
        transactions.append(Transaction(
            tx_id=f"tx-{index:06}", ts=ts, client_id=client.client_id, channel=channel,
            session_id=session_id, amount=round(amount, 2), currency=client.currency,
            beneficiary_id=agent_id or rng.choice(client.known_suppliers or [f"payee-{client_index:05}"]),
            beneficiary_is_new=rng.random() < 0.03, beneficiary_bank="Banque fictive",
            label=label, agent_id=agent_id,
        ))
    return Population(clients, devices, agents, sessions, transactions)
