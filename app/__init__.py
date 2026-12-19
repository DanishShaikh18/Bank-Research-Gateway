"""Bank Research Gateway Application Package."""

__all__ = ["root_agent"]


def __getattr__(name):
    if name == "root_agent":
        from app.agent import root_agent
        return root_agent
    raise AttributeError(name)
