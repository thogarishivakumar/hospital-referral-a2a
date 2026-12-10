import pytest

from referral import hospitals
from referral.partner import build_partner_agent
from referral.replay import ReplayLlm
from referral.servers import RunningAgent


@pytest.fixture
def sunrise(tmp_path):
    db = hospitals.init_db("sunrise", str(tmp_path / "sunrise.db"))
    agent = build_partner_agent("sunrise", db, ReplayLlm(model="replay"))
    server = RunningAgent(agent).start()
    yield server
    server.stop()


def test_card_is_served_at_the_well_known_path(sunrise):
    card = sunrise.card()
    assert card["name"] == "sunrise_hospital"
    assert card["description"].startswith("Sunrise Speciality")


def test_card_advertises_a_jsonrpc_interface_on_its_own_origin(sunrise):
    card = sunrise.card()
    interface = card["supportedInterfaces"][0]
    assert interface["protocolBinding"] == "JSONRPC"
    assert interface["protocolVersion"]
    assert interface["url"] == sunrise.base_url


def test_card_lists_the_skills_the_agent_has(sunrise):
    skills = {skill["id"] for skill in sunrise.card()["skills"]}
    assert any("hold_earliest_slot" in skill for skill in skills)
