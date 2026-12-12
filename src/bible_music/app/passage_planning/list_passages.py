from .mapping.saved_passage import to_list_passages_view
from .ports.outbound import PassagePlanCatalog
from .queries import ListPassagesQuery
from .views import ListPassagesView


class ListPassages:
    def __init__(self, plans: PassagePlanCatalog) -> None:
        self._plans = plans

    def __call__(self, query: ListPassagesQuery) -> ListPassagesView:
        return to_list_passages_view(self._plans.list_passages())
