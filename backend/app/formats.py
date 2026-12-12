import csv
import io

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from pydantic import ValidationError

from .industrial import Inspection

MAX_BYTES = 64 * 1024
SOAP_ENVELOPE = "{http://www.w3.org/2003/05/soap-envelope}"


def decode_inspection(body: bytes, media_type: str):
    if len(body) > MAX_BYTES:
        raise ValueError("Inspection exceeds payload limit")
    try:
        if media_type == "application/json":
            return Inspection.model_validate_json(body)
        if media_type == "text/csv":
            reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")), strict=True)
            header = reader.fieldnames or []
            rows = list(reader)
            if len(rows) != 1 or len(header) != len(set(header)) or None in rows[0]:
                raise ValueError("Expected one inspection row with unique columns")
            return Inspection.model_validate(rows[0])
        if media_type in {"application/xml", "text/xml", "application/soap+xml"}:
            root = ElementTree.fromstring(body, forbid_dtd=True, forbid_entities=True, forbid_external=True)
            if media_type == "application/soap+xml":
                if root.tag != SOAP_ENVELOPE + "Envelope" or len(root) != 1:
                    raise ValueError("Expected a SOAP envelope with one body")
                envelope_body = root[0]
                if envelope_body.tag != SOAP_ENVELOPE + "Body" or len(envelope_body) != 1:
                    raise ValueError("Expected one inspection in the SOAP body")
                root = envelope_body[0]
            if root.tag != "inspection" or root.attrib or any(child.attrib or len(child) for child in root):
                raise ValueError("Expected an inspection element with flat fields")
            if len(root) != len({child.tag for child in root}):
                raise ValueError("Duplicate inspection fields")
            return Inspection.model_validate({child.tag: child.text for child in root})
    except (ValidationError, UnicodeDecodeError, csv.Error, ElementTree.ParseError, DefusedXmlException):
        raise ValueError("Inspection failed format or schema validation") from None
    raise ValueError("Unsupported inspection format")
