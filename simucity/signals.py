"""Phase requests always pass through a common change interval."""

from dataclasses import dataclass


@dataclass
class Signal:
    axis: int = 0
    green: int = 0
    clearance: int = 0
    next_axis: int = 1

    def request(self, desired, priority=None, reselect=False):
        if self.clearance:
            return
        if priority is not None:
            desired = priority
        elif self.green >= 40:
            desired = 1 - self.axis
        if (reselect or desired != self.axis) and self.green >= (
            4 if priority is not None else 8
        ):
            self.next_axis = desired
            self.clearance = 4

    def state(self, links):
        color = "r" if self.clearance == 1 else "y" if self.clearance else "G"
        return "".join(color if axis == self.axis else "r" for axis in links)

    def advance(self):
        if self.clearance:
            self.clearance -= 1
            if not self.clearance:
                self.axis = self.next_axis
                self.green = 0
        else:
            self.green += 1
