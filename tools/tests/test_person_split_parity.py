"""The lab parser (panel.split_people) and the omics parser (omics_labels.split_people) must find the same people.

They are two implementations for now (the omics one keeps offsets for side-by-side profiles); this test keeps their
labels identical on every person-marking style the host documentation promises, so a change to one is caught."""
import pytest

from tools.lk import omics_labels, panel

CASES = {
    "participant": "Participant A:\nx 1\nParticipant B:\nx 2\n",
    "bare": "A:\nx 1\nB:\nx 2\n",
    "bold": "**Participant A:**\nx 1\n**Participant B:**\nx 2\n",
    "fullwidth": "患者甲：\nx 1\n患者乙：\nx 2\n",
    "jiayi": "甲：\nx 1\n乙：\nx 2\n",
    "kin": "我：\nx 1\n我老公：\nx 2\n",
    "sample": "Sample A:\nx 1\nSample B:\nx 2\n",
    "reversed": "Sample B:\nx 1\nSample A:\nx 2\n",
    "donor": "Donor 1:\nx 1\nDonor 2:\nx 2\n",
    "person": "Person A\nx 1\nPerson B\nx 2\n",
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_both_parsers_find_the_same_people(name):
    text = CASES[name]
    lab = [str(p["label"]) for p in panel.split_people(text)]
    omics = [str(x[0]) for x in omics_labels.split_people(text)]
    assert lab == omics
