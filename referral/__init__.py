"""Two hospital agents that talk to each other over the A2A protocol.

Each hospital keeps its own agent, its own data and its own process. The only
thing that crosses the boundary is an A2A message: an agent card, a JSON-RPC
call, and a task.
"""

__version__ = "0.1.0"
