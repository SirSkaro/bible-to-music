from collections.abc import Callable, Iterator
from dataclasses import fields, is_dataclass, make_dataclass
from enum import Enum
from importlib import import_module
from inspect import Parameter, Signature, isfunction, signature
from pkgutil import walk_packages
from types import FunctionType, ModuleType, NoneType, UnionType
from typing import (
    Union,
    get_args,
    get_origin,
    get_protocol_members,
    get_type_hints,
    is_protocol,
)

import pytest

from bible_music.app import arranging as arranging_app
from bible_music.app import generation as generation_app
from bible_music.app import passage_planning as passage_planning_app
from bible_music.app import production_objectives as production_objectives_app
from bible_music.app import production_runs as production_runs_app
from bible_music.app import settings as settings_app
from bible_music.app import take_review as take_review_app
from bible_music.app import views as shared_views
from bible_music.app.take_review.get_take import GetTake
from bible_music.app.take_review.queries import GetTakeQuery
from bible_music.app.take_review.views import TakeReviewView
from bible_music.domain.arrangement import Arrangement, ArrangementRevision
from bible_music.domain.creative_direction import (
    Authority,
    Direction,
    Latitude,
    ProducerBrief,
)
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.passage_plan import PermittedEnding, SongBoundaryPolicy
from bible_music.domain.production_deletion import SongPassageRetention
from bible_music.domain.production_objective import BatchIntervention
from bible_music.domain.scripture import (
    PassagePlanRevision,
    ScriptureRange,
    SongPassage,
)
from bible_music.domain.take import AudioRevisionRef, Take
from bible_music.domain.usd import USD

APPLICATIONS = (
    arranging_app,
    generation_app,
    passage_planning_app,
    production_objectives_app,
    production_runs_app,
    settings_app,
    take_review_app,
)
REQUEST_SCALARS = (bool, int, str, NoneType, Ellipsis)
VIEW_SCALARS = (*REQUEST_SCALARS, bytes)
UNION_TYPES = (Union, UnionType)
VALUE_CONTAINERS = (tuple, frozenset, *UNION_TYPES)
OUTBOUND_SCALARS = (*VIEW_SCALARS, float, complex)
REQUEST_DOMAIN_VALUES = frozenset(
    {
        ArrangementRevision,
        AudioRevisionRef,
        GeneratorIdentity,
        Authority,
        BatchIntervention,
        Direction,
        Latitude,
        PassagePlanRevision,
        PermittedEnding,
        ProducerBrief,
        ScriptureRange,
        SongBoundaryPolicy,
        SongPassage,
        SongPassageRetention,
        USD,
    }
)

pytestmark = [pytest.mark.nfr, pytest.mark.q4]


def use_case_modules(application: ModuleType) -> Iterator[ModuleType]:
    yield application
    package = application.__name__
    support_packages = (f"{package}.mapping", f"{package}.ports")
    for info in walk_packages(application.__path__, f"{package}."):
        if any(
            info.name == package or info.name.startswith(f"{package}.")
            for package in support_packages
        ):
            continue
        yield import_module(info.name)


def public_use_cases(application: ModuleType) -> Iterator[FunctionType]:
    for module in use_case_modules(application):
        for name, candidate in vars(module).items():
            if name.startswith("_"):
                continue
            if isfunction(candidate) and candidate.__module__ == module.__name__:
                yield candidate
            elif (
                isinstance(candidate, type) and candidate.__module__ == module.__name__
            ):
                method = vars(candidate).get("__call__")
                if isfunction(method):
                    yield method


def declared_ports(module: ModuleType) -> Iterator[type]:
    for name, candidate in vars(module).items():
        if (
            not name.startswith("_")
            and isinstance(candidate, type)
            and candidate.__module__ == module.__name__
        ):
            assert is_protocol(candidate), f"{name} must be a protocol"
            yield candidate


def public_signature(entry: FunctionType) -> Signature:
    declared = signature(entry)
    parameters = tuple(declared.parameters.values())
    if entry.__name__ == "__call__":
        parameters = parameters[1:]
    hints = get_type_hints(entry)
    return declared.replace(
        parameters=(
            parameter.replace(annotation=hints.get(parameter.name, Parameter.empty))
            for parameter in parameters
        ),
        return_annotation=hints.get("return", Signature.empty),
    )


def assert_value_fields(
    annotation: object,
    field_path: str,
    allowed: Callable[[type], bool],
    scalars: tuple[object, ...],
) -> None:
    if annotation in scalars:
        return
    if get_origin(annotation) in VALUE_CONTAINERS:
        for argument in contract_elements(annotation, field_path, scalars):
            assert_value_fields(argument, field_path, allowed, scalars)
        return
    assert isinstance(annotation, type) and allowed(annotation), (
        f"{field_path} exposes an unapproved type {annotation!r}"
    )
    if issubclass(annotation, Enum):
        return
    assert is_dataclass(annotation) and annotation.__dataclass_params__.frozen, (
        f"{field_path} must use an immutable value"
    )
    field_types = get_type_hints(annotation)
    for field in fields(annotation):
        assert_value_fields(
            field_types[field.name], f"{field_path}.{field.name}", allowed, scalars
        )


def contract_elements(
    annotation: object, path: str, scalars: tuple[object, ...]
) -> tuple[object, ...]:
    elements = get_args(annotation)
    if get_origin(annotation) in UNION_TYPES:
        present = tuple(element for element in elements if element is not NoneType)
        assert len(present) == 1 or all(element in scalars for element in present), (
            f"{path} requires a dedicated contract for each structured alternative"
        )
    return elements


def assert_request_type(annotation: object, path: str, application: ModuleType) -> None:
    request_suffixes = {
        f"{application.__name__}.commands": "Command",
        f"{application.__name__}.queries": "Query",
    }
    assert isinstance(annotation, type) and is_dataclass(annotation), (
        f"{path} must be a command or query dataclass"
    )
    suffix = request_suffixes.get(annotation.__module__)
    assert suffix and annotation.__name__.endswith(suffix), (
        f"{path} must use a command or query owned by {application.__name__}"
    )

    def request_value(value: type) -> bool:
        return value.__module__ in request_suffixes or value in REQUEST_DOMAIN_VALUES

    assert_value_fields(annotation, path, request_value, REQUEST_SCALARS)


def assert_outbound_type(annotation: object, path: str) -> None:
    if annotation in OUTBOUND_SCALARS:
        return
    if get_origin(annotation) in VALUE_CONTAINERS:
        for argument in contract_elements(annotation, path, OUTBOUND_SCALARS):
            assert_outbound_type(argument, path)
        return
    assert isinstance(annotation, type) and annotation.__module__.startswith(
        "bible_music.domain."
    ), f"{path} exposes a type outside the domain: {annotation!r}"


USE_CASES = tuple(
    pytest.param(application, use_case, id=use_case.__qualname__)
    for application in APPLICATIONS
    for use_case in public_use_cases(application)
)


@pytest.mark.parametrize("application", APPLICATIONS, ids=lambda app: app.__name__)
def test_the_application_exposes_use_cases(application: ModuleType) -> None:
    assert tuple(public_use_cases(application))


@pytest.mark.parametrize(("application", "use_case"), USE_CASES)
def test_public_use_case_accepts_one_typed_request(
    application: ModuleType, use_case: FunctionType
) -> None:
    parameters = public_signature(use_case).parameters
    assert len(parameters) == 1
    (parameter,) = parameters.values()
    assert parameter.kind is Parameter.POSITIONAL_OR_KEYWORD
    assert parameter.default is Parameter.empty
    assert_request_type(
        parameter.annotation, f"{use_case.__qualname__}.{parameter.name}", application
    )


@pytest.mark.parametrize(("application", "use_case"), USE_CASES)
def test_public_use_case_returns_an_app_owned_immutable_view(
    application: ModuleType, use_case: FunctionType
) -> None:
    result_type = get_type_hints(use_case).get("return")
    assert is_dataclass(result_type), (
        f"{use_case.__qualname__} must return a typed view"
    )

    def view_value(value: type) -> bool:
        return value.__module__ in (
            f"{application.__name__}.views",
            shared_views.__name__,
        )

    assert_value_fields(result_type, use_case.__qualname__, view_value, VIEW_SCALARS)


@pytest.mark.parametrize("application", APPLICATIONS, ids=lambda app: app.__name__)
def test_public_use_cases_match_their_inbound_port_signatures(
    application: ModuleType,
) -> None:
    inbound = import_module(f"{application.__name__}.ports.inbound")
    port_signatures = set()
    for port in declared_ports(inbound):
        method = vars(port).get("__call__")
        assert isfunction(method), f"{port.__name__} must declare a callable contract"
        port_signatures.add(public_signature(method))

    use_case_signatures = {
        public_signature(use_case) for use_case in public_use_cases(application)
    }
    assert use_case_signatures == port_signatures


@pytest.mark.parametrize("application", APPLICATIONS, ids=lambda app: app.__name__)
def test_outbound_ports_speak_the_domain_language(application: ModuleType) -> None:
    outbound = import_module(f"{application.__name__}.ports.outbound")
    protocols = tuple(declared_ports(outbound))
    assert protocols
    for protocol in protocols:
        members = get_protocol_members(protocol)
        assert members, f"{protocol.__name__} needs an operation"
        for name in sorted(members):
            method = getattr(protocol, name, None)
            path = f"{protocol.__name__}.{name}"
            assert isfunction(method), f"{path} must be a port operation"
            contract = public_signature(method)
            for parameter in contract.parameters.values():
                if parameter.name != "self":
                    assert_outbound_type(
                        parameter.annotation, f"{path}.{parameter.name}"
                    )
            assert_outbound_type(contract.return_annotation, f"{path}.return")


@pytest.mark.parametrize(
    ("module", "suffix"), (("commands", "Command"), ("queries", "Query"))
)
def test_request_contract_rejects_a_frozen_aggregate_inside_a_collection(
    module: str, suffix: str
) -> None:
    request_type = make_dataclass(
        f"InvalidTake{suffix}",
        [("takes", tuple[Take, ...])],
        frozen=True,
        module=f"{take_review_app.__name__}.{module}",
    )
    with pytest.raises(
        AssertionError, match=r"request\.takes exposes an unapproved type .*Take"
    ):
        assert_request_type(request_type, "request", take_review_app)


@pytest.mark.parametrize(
    "annotation", [tuple[GetTakeQuery, ...], TakeReviewView, GetTake]
)
def test_outbound_contract_rejects_application_types(annotation: object) -> None:
    with pytest.raises(AssertionError, match="exposes a type outside the domain"):
        assert_outbound_type(annotation, "port.method")


def test_request_contract_requires_a_dedicated_target() -> None:
    request = make_dataclass(
        "AmbiguousQuery",
        [("target", tuple[AudioRevisionRef | PassagePlanRevision, ...])],
        frozen=True,
        module=f"{take_review_app.__name__}.queries",
    )
    with pytest.raises(AssertionError, match="requires a dedicated contract"):
        assert_request_type(request, "request", take_review_app)


def test_outbound_contract_requires_a_dedicated_result() -> None:
    with pytest.raises(AssertionError, match="requires a dedicated contract"):
        assert_outbound_type(Take | Arrangement | None, "port.return")
