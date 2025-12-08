from typing import Any, Callable, Union


__all__ = ["PageMethod"]


class PageMethod:
    """
    Represents a method to be called (and awaited if necessary) on a
    Pydoll tab, such as "click", "wait_for_selector", "evaluate", etc.

    If a callable is received, it will be called with the tab as its first argument.
    Any additional arguments are passed to the callable after the tab.
    """

    def __init__(self, method: Union[str, Callable], *args, **kwargs) -> None:
        self.method: Union[str, Callable] = method
        self.args: tuple = args
        self.kwargs: dict = kwargs
        self.result: Any = None

    def __str__(self) -> str:
        return f"<{self.__class__.__name__} for method '{self.method}'>"

    __repr__ = __str__
