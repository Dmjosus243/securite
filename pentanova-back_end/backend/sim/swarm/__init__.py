from backend.sim.swarm.atk01_sim_swap import SimSwap
from backend.sim.swarm.atk02_phishing import Phishing
from backend.sim.swarm.atk03_structuring import Structuring
from backend.sim.swarm.atk04_agent_collusion import AgentCollusion
from backend.sim.swarm.atk05_credential_stuffing import CredentialStuffing
from backend.sim.swarm.atk06_ddos import Diversion
from backend.sim.swarm.atk07_session_hijack import SessionAnomaly
from backend.sim.swarm.atk08_api_abuse import ApiAnomaly
from backend.sim.swarm.atk09_vishing import Vishing
from backend.sim.swarm.atk10_supplier_fraud import SupplierChange
from backend.sim.swarm.atk11_malware import DeviceAnomaly

TRAINING_CASES = (
    SimSwap, Phishing, Structuring, AgentCollusion, CredentialStuffing, Diversion, SessionAnomaly, ApiAnomaly, Vishing, SupplierChange
)
HOLDOUT_CASE = DeviceAnomaly
