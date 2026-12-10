from referral import flow
from tests.conftest import run


def test_the_second_hospital_holds_the_slot(tmp_path):
    result = run(flow.run_referral(workdir=str(tmp_path)))

    transcript = "\n".join(result["transcript"])
    assert "[referral_coordinator] asks sunrise_hospital over A2A" in transcript
    assert "[referral_coordinator] asks greenview_hospital over A2A" in transcript
    assert "Hold reference HLD-" in transcript

    assert result["holds"]["sunrise"] == []
    greenview = result["holds"]["greenview"]
    assert len(greenview) == 1
    assert greenview[0]["patient_ref"] == flow.PATIENT_REF
    assert greenview[0]["date"] < result["deadline"]


def test_the_deadline_is_respected(tmp_path):
    result = run(flow.run_referral(workdir=str(tmp_path)))
    for held in result["holds"]["greenview"]:
        assert held["date"] <= result["deadline"]


def test_each_hospital_reaches_the_coordinator_as_a_tool(tmp_path):
    result = run(flow.run_referral(workdir=str(tmp_path)))
    assert set(result["coordinator_tools"]) == {"sunrise_hospital", "greenview_hospital"}
