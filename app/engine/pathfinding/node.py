from __future__ import annotations

class Node():
    """A tile as pathfinding sees it. A search keeps what it finds about each node to itself"""
    __slots__ = ['reachable', 'cost', 'x', 'y']

    def __init__(self, x: int, y: int, reachable: bool, cost: float):
        """
        Initialize new cell
        reachable - is cell reachable? is not a wall?
        cost - how many movement points to reach
        """
        self.reachable: bool = reachable
        self.cost: float = cost
        self.x: int = x
        self.y: int = y

    def __gt__(self, n: float) -> bool:
        return self.cost > n

    def __lt__(self, n: float) -> bool:
        return self.cost < n

    def __repr__(self) -> str:
        return "Node(%d, %d): cost=%d, %s" % (self.x, self.y, self.cost, self.reachable)
