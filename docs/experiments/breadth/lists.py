"""Isolate the effect of history from the choice of storage."""

from shared import W
from studies import Cards, Cohorts, CohortStudiesTask, Poker
from streams import Occupancy, BlindSpectrumMonitoringTask, play


class ListHistory:
    def reset(self):
        super().reset()
        self.notes = {}

    def history(self, topic, obs):
        if not hasattr(self, "notes"):
            self.notes = {}
        notes = self.notes.setdefault(topic, [])
        notes.append(obs)
        return list(notes)


class ListCards(ListHistory, Cards):
    pass


class ListStudies(ListHistory, Cohorts):
    pass


class ListBand(ListHistory, Occupancy):
    pass


if __name__ == "__main__":
    for task, system, name, count, key in [
        (Poker, ListCards, "exploitable_poker", 120, "cards"),
        (CohortStudiesTask, ListStudies, "cohort_studies", 20, "study"),
        (
            BlindSpectrumMonitoringTask,
            ListBand,
            "blind_spectrum_monitoring",
            90,
            "band",
        ),
    ]:
        play(task, system, name, True, count, key + "-list")
        assert (W / (key + "-list.json")).read_bytes() == (
            W / (key + "-1.json")
        ).read_bytes()
