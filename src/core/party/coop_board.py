"""Coordinates are percentages on a 2:1 board. Links use zero-based node indices."""


def require(condition):
    if not condition:
        raise ValueError("party_coop_blocked")


class Board:
    limit = 8

    def __init__(self, nodes, **state):
        self.data = dict(nodes=nodes, links=[], time=0, result="", **state)

    def join(self, members):
        pass

    def release(self, uid):
        pass

    def pay(self, **cost):
        require(all(self.data[k] >= v for k, v in cost.items()))
        for k, v in cost.items():
            self.data[k] -= v
