"""DEXPI 1.3 / Proteus 4.1.1 XML export and import for P&ID extractions (ADE-14).

Emits a real Proteus ``<PlantModel>`` — PlantInformation, the minimal
PlantStructure chain, Equipment (+Nozzle), PipingNetworkSystem /
PipingNetworkSegment / PipingComponent, ProcessInstrumentationFunction,
InformationFlow and PipeOffPageConnector — with ``ComponentClass`` and
``ComponentClassURI`` attributes, matching the structure of the DEXPI e.V.
reference files that ``src/eval/pid_ground_truth.py`` parses.

ISA tags are split into function code and loop number on export
(``split_isa_tag``); instruments also carry the split attributes
(ProcessInstrumentationFunctionCategoryAssignmentClass /
ProcessInstrumentationFunctionsAssignmentClass /
ProcessInstrumentationFunctionNumberAssignmentClass) the way real Proteus
files do, plus a TagNameAssignmentClass carrying the full tag so
``parse_dexpi_xml`` can round-trip it exactly.

Pure stdlib (xml.etree), deterministic, no LLM and no network.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

# ComponentClass -> ComponentClassURI. posccaesar RDS URIs are used where the
# class is common in the DEXPI reference set; sandbox.dexpi.org otherwise.
_CLASS_URIS: dict[str, str] = {
    "Isa95Enterprise": "http://data.posccaesar.org/rdl/RDS10418236543",
    "SiteIsa95": "http://data.posccaesar.org/rdl/RDS10418236632",
    "IndustrialComplexIso10209-2012": "http://sandbox.dexpi.org/rdl/IndustrialComplexIso10209-2012",
    "ProcessPlant": "http://data.posccaesar.org/rdl/RDS7151859",
    "PlantSectionIso10209-2012": "http://sandbox.dexpi.org/rdl/PlantSectionIso10209-2012",
    "PipingNetworkSystem": "http://data.posccaesar.org/rdl/RDS270359",
    "PipingNetworkSegment": "http://data.posccaesar.org/rdl/RDS267704",
    "ProcessInstrumentationFunction": "http://sandbox.dexpi.org/rdl/ProcessInstrumentationFunction",
    "ProcessInstrumentationFunctionLabel": "http://sandbox.dexpi.org/rdl/ProcessInstrumentationFunctionLabel",
    "EquipmentTagNameLabel": "http://sandbox.dexpi.org/rdl/EquipmentTagNameLabel",
    "EquipmentBarLabel": "http://sandbox.dexpi.org/rdl/EquipmentBarLabel",
    "Nozzle": "http://data.posccaesar.org/rdl/RDS415214",
    "NozzleStandardLabel": "http://sandbox.dexpi.org/rdl/NozzleStandardLabel",
    "ProcessColumn": "http://data.posccaesar.org/rdl/RDS4316825224",
    "OperatedValve": "http://sandbox.dexpi.org/rdl/OperatedValve",
    "FlowInPipeOffPageConnector": "http://sandbox.dexpi.org/rdl/FlowInPipeOffPageConnector",
    "FlowOutPipeOffPageConnector": "http://sandbox.dexpi.org/rdl/FlowOutPipeOffPageConnector",
}
_SANDBOX_URI = "http://sandbox.dexpi.org/rdl/"


def _uri(component_class: str) -> str:
    return _CLASS_URIS.get(component_class, _SANDBOX_URI + component_class)


_SEPARATORS = " \t-_./"


def split_isa_tag(tag: str) -> tuple[str, str, str]:
    """Split an ISA tag into (letters-prefix, middle letters, loop number).

    'PIS-275003' -> ('P', 'IS', '275003'); 'K 2750' -> ('K', '', '2750');
    'FCV-104.01' -> ('F', 'CV', '104.01'). Manual scan, not a regex: nested
    quantifiers over attacker-controlled tags are a ReDoS risk (CodeQL
    py/polynomial-redos). Falls back to ('', '', tag) when the tag has no
    recognisable letter/number split.
    """
    text = str(tag or "").strip()

    def letter_run(start: int) -> tuple[str, int]:
        end = start
        while end < len(text) and text[end].isalpha():
            end += 1
        return text[start:end], end

    def skip_separators(start: int) -> int:
        while start < len(text) and text[start] in _SEPARATORS:
            start += 1
        return start

    prefix, i = letter_run(0)
    i = skip_separators(i)
    middle, i = letter_run(i)
    i = skip_separators(i)
    number = text[i:].strip(_SEPARATORS)
    if not prefix or not number:
        return "", "", text
    return prefix[:1], prefix[1:] + middle, number


def _esc(text: Any) -> str:
    return str(text if text is not None else "")


def _sub(parent: ET.Element, tag: str, **attrs: Any) -> ET.Element:
    el = ET.SubElement(parent, tag)
    for key, value in attrs.items():
        if value is not None:
            el.set(key, _esc(value))
    return el


def _generic_attributes(parent: ET.Element, values: dict[str, str]) -> None:
    """Emit a DexpiAttributes GenericAttributes block (the Proteus convention)."""
    items = [(k, v) for k, v in values.items() if v not in (None, "")]
    if not items:
        return
    ga = _sub(parent, "GenericAttributes", Set="DexpiAttributes", Number=str(len(items)))
    for name, value in items:
        _sub(
            ga,
            "GenericAttribute",
            AttributeURI=_SANDBOX_URI + name,
            Format="string",
            Name=name,
            Value=value,
        )


def _position(parent: ET.Element, x: float = 0.0, y: float = 0.0) -> None:
    pos = _sub(parent, "Position")
    _sub(pos, "Location", X=x, Y=y, Z=0)
    _sub(pos, "Axis", X=0, Y=0, Z=1)
    _sub(pos, "Reference", X=1, Y=0, Z=0)


def _centerline(parent: ET.Element, points: list[tuple[float, float]]) -> None:
    cl = _sub(parent, "CenterLine", NumPoints=str(len(points)))
    _sub(cl, "Presentation", B=0.0, G=0.0, R=0.0, LineType=0, LineWeight=0.0003)
    for x, y in points:
        _sub(cl, "Coordinate", X=x, Y=y)


def _bbox_points(item: dict[str, Any]) -> list[tuple[float, float]]:
    bbox = item.get("bbox") or item.get("bbox_pixel")
    if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
        x1, y1, x2, y2 = (float(v) for v in bbox)
        return [(x1, y1), (x2, y2)]
    return [(0.0, 0.0), (1.0, 1.0)]


def _plant_structure(root: ET.Element, header: dict[str, Any]) -> None:
    """Minimal Isa95 hierarchy matching the reference files' shape."""
    chain = [
        ("Isa95Enterprise-1", "Isa95Enterprise"),
        ("SiteIsa95-1", "SiteIsa95"),
        ("IndustrialComplexIso10209-2012-1", "IndustrialComplexIso10209-2012"),
        ("ProcessPlant-1", "ProcessPlant"),
        ("PlantSectionIso10209-2012-1", "PlantSectionIso10209-2012"),
    ]
    for i, (item_id, cls) in enumerate(chain):
        el = _sub(
            root,
            "PlantStructureItem",
            ID=item_id,
            ComponentClass=cls,
            ComponentClassURI=_uri(cls),
        )
        if i > 0:
            _sub(el, "Association", ItemID=chain[i - 1][0], Type="is a part of")
        if i < len(chain) - 1:
            _sub(el, "Association", ItemID=chain[i + 1][0], Type="is a collection including")
    plant = root.find("PlantStructureItem[@ID='ProcessPlant-1']")
    if plant is not None:
        _generic_attributes(
            plant,
            {
                "DrawingNumberAssignmentClass": header.get("drawing_number", ""),
                "DrawingTitleAssignmentClass": header.get("drawing_title", ""),
                "DrawingRevisionAssignmentClass": header.get("revision", ""),
                "ProjectNameAssignmentClass": header.get("project_name", ""),
                "UnitAreaAssignmentClass": header.get("unit_area", ""),
            },
        )


def _tag_attrs(tag: str) -> dict[str, str]:
    """GenericAttributes carrying a full tag plus its ISA split parts."""
    prefix, middle, number = split_isa_tag(tag)
    values = {"TagNameAssignmentClass": tag}
    if prefix:
        values["TagNamePrefixAssignmentClass"] = prefix
    if middle:
        values["TagNameSuffixAssignmentClass"] = middle
    if number:
        values["TagNameSequenceNumberAssignmentClass"] = number
    return values


def _equipment(root: ET.Element, node: dict[str, Any]) -> ET.Element:
    node_type = _esc(node.get("type") or "Equipment")
    cls = node_type if node_type[:1].isupper() else node_type.title().replace(" ", "")
    el = _sub(
        root,
        "Equipment",
        ID=_esc(node.get("id") or f"Equipment-{_next_id('Equipment')}"),
        ComponentClass=cls or "Equipment",
        ComponentClassURI=_uri(cls or "Equipment"),
    )
    tag = _esc(node.get("tag") or node.get("tag_name") or "")
    _generic_attributes(el, _tag_attrs(tag))
    _sub(el, "Association", ItemID="PlantSectionIso10209-2012-1", Type="is a part of")
    _position(el)
    if tag:
        label = _sub(
            el,
            "Label",
            ID=f"{el.get('ID')}-TagNameLabel",
            ComponentClass="EquipmentTagNameLabel",
            ComponentClassURI=_uri("EquipmentTagNameLabel"),
        )
        text = _sub(
            label,
            "Text",
            Font="Calibri",
            Height=0.004,
            String=tag,
            Width=0,
            Justification="CenterCenter",
        )
        _sub(text, "Presentation", B=0.0, G=0.0, R=0.0)
        _position(text)
    for nozzle in node.get("nozzles") or []:
        if not isinstance(nozzle, dict):
            continue
        noz = _sub(
            el,
            "Nozzle",
            ID=_esc(nozzle.get("id") or f"{el.get('ID')}-Nozzle-{_next_id('Nozzle')}"),
            ComponentClass="Nozzle",
            ComponentClassURI=_uri("Nozzle"),
        )
        _generic_attributes(
            noz,
            {
                "SubTagNameAssignmentClass": _esc(nozzle.get("id") or ""),
                "NominalDiameterRepresentationAssignmentClass": _esc(
                    nozzle.get("nominal_diameter") or ""
                ),
            },
        )
        cp = _sub(noz, "ConnectionPoints", NumPoints="2")
        _sub(cp, "Node", ID=f"{noz.get('ID')}-Node-0")
        _sub(cp, "Node", ID=f"{noz.get('ID')}-Node-1", Type="process")
        _position(noz)
    return el


# Serialisation helpers that need the root element without threading it through
# every call (kept module-local; single-threaded by contract).
_counters: dict[str, int] = {}


def _next_id(prefix: str) -> int:
    _counters[prefix] = _counters.get(prefix, 0) + 1
    return _counters[prefix]


def _valve_class(valve: dict[str, Any]) -> str:
    vtype = str(valve.get("valve_type") or "").lower()
    if "gate" in vtype:
        return "GateValve"
    if "globe" in vtype:
        return "GlobeValve"
    if "ball" in vtype:
        return "BallValve"
    if "check" in vtype or "non-return" in vtype:
        return "CheckValve"
    if "control" in vtype or valve.get("actuator"):
        return "OperatedValve"
    return "Valve"


def _piping_component(parent: ET.Element, kind: str, item: dict[str, Any], cls: str) -> ET.Element:
    el = _sub(
        parent,
        kind,
        ID=_esc(item.get("id") or f"{cls}-{_next_id(cls)}"),
        ComponentClass=cls,
        ComponentClassURI=_uri(cls),
    )
    tag = _esc(item.get("tag") or item.get("label") or "")
    attrs: dict[str, str] = {}
    if tag:
        attrs.update(_tag_attrs(tag))
    if kind == "PipeOffPageConnector":
        attrs["PipeOffPageConnectorNumber"] = tag or _esc(item.get("id") or "")
    elif item.get("line_number"):
        attrs["LineNumberAssignmentClass"] = _esc(item["line_number"])
    _generic_attributes(el, attrs)
    _position(el)
    return el


def serialize_to_dexpi_xml(extraction: dict[str, Any], *, drawing: str = "") -> str:
    """Serialize an extraction dict to a Proteus 4.1.1 ``<PlantModel>`` document.

    Accepts the pid-dexpi-digitizer schema (nodes/valves/instruments/
    off_page_connectors/edges) and the older graph shape
    (``{"nodes": [{id,type,tag,bbox}], "edges": [{source,target,type}]}``);
    graph edges are mapped source->from_id, target->to_id.
    """
    _counters.clear()
    data = _normalize(extraction)
    root = ET.Element("PlantModel")

    now = datetime.now(timezone.utc)
    _sub(
        root,
        "PlantInformation",
        Application="Dexpi",
        ApplicationVersion="1.3.1",
        Date=now.date().isoformat(),
        Discipline="PID",
        Is3D="no",
        OriginatingSystem=drawing or "ade",
        SchemaVersion="4.1.1",
        Time=now.strftime("%H:%M:%S"),
        Units="m",
    )
    _sub(root.find("PlantInformation"), "UnitsOfMeasure")

    _plant_structure(root, data.get("header") or {})

    for node in data.get("nodes") or []:
        _equipment(root, node)

    # Piping: one network system holding one segment per edge. Valves and
    # off-page connectors nest inside the segment whose line_number matches;
    # unmatched ones attach to the first segment (or the system when there are
    # no edges), which parse_dexpi_xml still finds via iter().
    edges = [e for e in (data.get("edges") or []) if isinstance(e, dict)]
    valves = [v for v in (data.get("valves") or []) if isinstance(v, dict)]
    opc = [o for o in (data.get("off_page_connectors") or []) if isinstance(o, dict)]
    needs_piping = edges or valves or opc
    system = None
    segments: list[ET.Element] = []
    if needs_piping:
        system = _sub(
            root,
            "PipingNetworkSystem",
            ID="PipingNetworkSystem-1",
            ComponentClass="PipingNetworkSystem",
            ComponentClassURI=_uri("PipingNetworkSystem"),
        )
        _sub(system, "Association", ItemID="PlantSectionIso10209-2012-1", Type="is a part of")
        line_to_segment: dict[str, ET.Element] = {}
        for edge in edges:
            seg = _sub(
                system,
                "PipingNetworkSegment",
                ID=_esc(
                    edge.get("id")
                    or f"PipingNetworkSegment-{_next_id('PipingNetworkSegment')}"
                ),
                ComponentClass="PipingNetworkSegment",
                ComponentClassURI=_uri("PipingNetworkSegment"),
            )
            _generic_attributes(
                seg,
                {
                    "SegmentNumberAssignmentClass": _esc(edge.get("id") or ""),
                    "LineNumberAssignmentClass": _esc(edge.get("line_number") or ""),
                    "NominalDiameterRepresentationAssignmentClass": _esc(
                        edge.get("diameter") or ""
                    ),
                    "PipingClassCodeAssignmentClass": _esc(edge.get("piping_class") or ""),
                },
            )
            _centerline(seg, _bbox_points(edge))
            _sub(
                seg,
                "Connection",
                FromID=_esc(edge.get("from_id") or edge.get("source") or ""),
                ToID=_esc(edge.get("to_id") or edge.get("target") or ""),
            )
            segments.append(seg)
            if edge.get("line_number"):
                line_to_segment[str(edge["line_number"])] = seg
        fallback = segments[0] if segments else system
        for valve in valves:
            target = line_to_segment.get(str(valve.get("line_number") or ""), fallback)
            _piping_component(target, "PipingComponent", valve, _valve_class(valve))
        for connector in opc:
            direction = str(connector.get("direction") or "").lower()
            cls = (
                "FlowInPipeOffPageConnector"
                if ("in" in direction or "inlet" in direction)
                else "FlowOutPipeOffPageConnector"
            )
            target = line_to_segment.get(str(connector.get("line_number") or ""), fallback)
            _piping_component(target, "PipeOffPageConnector", connector, cls)

    for instrument in data.get("instruments") or []:
        if not isinstance(instrument, dict):
            continue
        tag = _esc(instrument.get("tag") or "")
        prefix, middle, number = split_isa_tag(tag)
        func_code = _esc(instrument.get("function_code") or "") or (prefix + middle)
        loop = _esc(instrument.get("loop_number") or "") or number
        pif = _sub(
            root,
            "ProcessInstrumentationFunction",
            ID=_esc(instrument.get("id") or f"ProcessInstrumentationFunction-{_next_id('PIF')}"),
            ComponentClass="ProcessInstrumentationFunction",
            ComponentClassURI=_uri("ProcessInstrumentationFunction"),
        )
        _generic_attributes(
            pif,
            {
                "TagNameAssignmentClass": tag,
                "ProcessInstrumentationFunctionCategoryAssignmentClass": func_code[:1],
                "ProcessInstrumentationFunctionsAssignmentClass": func_code[1:] or func_code,
                "ProcessInstrumentationFunctionNumberAssignmentClass": loop,
                "LocationSpecializationValue": _esc(instrument.get("location") or ""),
            },
        )
        _sub(pif, "Association", ItemID="PlantSectionIso10209-2012-1", Type="is a part of")
        _position(pif)
        if tag:
            label = _sub(
                pif,
                "Label",
                ID=f"{pif.get('ID')}-Label",
                ComponentClass="ProcessInstrumentationFunctionLabel",
                ComponentClassURI=_uri("ProcessInstrumentationFunctionLabel"),
            )
            text = _sub(
                label,
                "Text",
                Font="Calibri",
                Height=0.002,
                String=tag,
                Width=0,
                Justification="CenterCenter",
            )
            _sub(text, "Presentation", B=0.0, G=0.0, R=0.0)
            _position(text)

    return ET.tostring(root, encoding="unicode")


def _normalize(extraction: dict[str, Any]) -> dict[str, Any]:
    """Accept the pid-dexpi-digitizer schema or the older graph shape."""
    data = dict(extraction or {})
    edges = data.get("edges") or []
    normalised_edges = []
    for edge in edges:
        if not isinstance(edge, dict):
            continue
        e = dict(edge)
        if "from_id" not in e and "source" in e:
            e["from_id"] = e["source"]
        if "to_id" not in e and "target" in e:
            e["to_id"] = e["target"]
        if "edge_type" in e and "piping_class" not in e:
            e["piping_class"] = e["edge_type"]
        normalised_edges.append(e)
    data["edges"] = normalised_edges
    return data


# --- parsing ---------------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _generic_value(el: ET.Element, name: str) -> str:
    for ga in el.iter("GenericAttribute"):
        if ga.get("Name") == name:
            return ga.get("Value") or ""
    return ""


def _tag_of(el: ET.Element) -> str:
    return _generic_value(el, "TagNameAssignmentClass")


def parse_dexpi_xml(xml: str) -> dict[str, Any]:
    """Parse a Proteus/DEXPI ``<PlantModel>`` document back into an extraction dict.

    Returns the pid-dexpi-digitizer categories (nodes, valves, instruments,
    edges, off_page_connectors). Malformed XML and non-PlantModel roots raise
    ValueError — never swallowed.
    """
    # defusedxml blocks entity-expansion attacks that stdlib ElementTree does
    # not (CodeQL py/xml-bomb); it is a declared dependency.
    from defusedxml import ElementTree as SafeET

    try:
        root = SafeET.fromstring(xml)
    except SafeET.ParseError as exc:
        raise ValueError(f"malformed DEXPI XML: {exc}") from exc
    if _local(root.tag) != "PlantModel":
        raise ValueError(
            f"not a DEXPI document: root element is {_local(root.tag)!r}, expected 'PlantModel'"
        )

    nodes: list[dict[str, Any]] = []
    valves: list[dict[str, Any]] = []
    instruments: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    connectors: list[dict[str, Any]] = []

    for el in root.iter():
        tag = _local(el.tag)
        cls = el.get("ComponentClass", "")
        item_id = el.get("ID", "")
        if tag == "Equipment":
            nodes.append({"id": item_id, "tag": _tag_of(el), "type": cls})
        elif tag == "PipingComponent" and cls.endswith("Valve"):
            valves.append({"id": item_id, "tag": _tag_of(el), "valve_type": cls})
        elif tag == "ProcessInstrumentationFunction":
            instruments.append(
                {
                    "id": item_id,
                    "tag": _tag_of(el),
                    "function_code": _generic_value(
                        el, "ProcessInstrumentationFunctionsAssignmentClass"
                    ),
                    "loop_number": _generic_value(
                        el, "ProcessInstrumentationFunctionNumberAssignmentClass"
                    ),
                }
            )
        elif tag == "PipeOffPageConnector":
            direction = "inlet" if cls.startswith("FlowIn") else "outlet"
            connectors.append(
                {
                    "id": item_id,
                    "tag": _tag_of(el) or _generic_value(el, "PipeOffPageConnectorNumber"),
                    "label": "",
                    "direction": direction,
                }
            )
        elif tag == "PipingNetworkSegment":
            conn = next((c for c in el if _local(c.tag) == "Connection"), None)
            edges.append(
                {
                    "id": item_id,
                    "from_id": conn.get("FromID", "") if conn is not None else "",
                    "to_id": conn.get("ToID", "") if conn is not None else "",
                    "line_number": _generic_value(el, "LineNumberAssignmentClass"),
                    "diameter": _generic_value(
                        el, "NominalDiameterRepresentationAssignmentClass"
                    ),
                    "piping_class": _generic_value(el, "PipingClassCodeAssignmentClass"),
                }
            )

    return {
        "nodes": nodes,
        "valves": valves,
        "instruments": instruments,
        "edges": edges,
        "off_page_connectors": connectors,
    }
