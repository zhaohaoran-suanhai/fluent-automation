# Python Script, API Version = V241
# ruff: noqa: I001, UP030, UP031, UP032
import json
import os
import sys

from SpaceClaim.Api.V241 import Application


request_path = os.path.join(os.getcwd(), "spaceclaim_request.json")
with open(request_path) as stream:
    request = json.load(stream)

version = Application.Version
result = {
    "ok": True,
    "application_version": "{0}.{1}.{2}".format(
        version.MajorReleaseNumber,
        version.MinorReleaseNumber,
        version.ServicePack,
    ),
    "api_version": "V241",
    "python_version": sys.version,
}
with open(request["result_path"], "w") as stream:
    json.dump(result, stream, indent=2)
