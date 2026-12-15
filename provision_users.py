"""Plan Linux-style lab accounts and write a new isolated registry, not system accounts."""
import argparse
import json
from pathlib import Path
import re
import sys

MIN_ID, MAX_ID = 2000, 29999
MAX_BYTES = 512 * 1024
NAME = re.compile(r"[a-z][a-z0-9_-]{0,30}")
SHELLS = ("/bin/bash", "/bin/sh", "/usr/sbin/nologin")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def read(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Input exceeds 512 KiB")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys)


def names(values, field):
    if not isinstance(values, list) or len(values) > 500:
        raise ValueError(f"{field} must be a list of at most 500 entries")
    if any(not isinstance(name, str) or not NAME.fullmatch(name) for name in values):
        raise ValueError(f"{field} contains an invalid Linux-style name")
    if len(set(values)) != len(values) or "root" in values:
        raise ValueError(f"{field} contains a duplicate or reserved name")
    return values


def fields(record, expected, label):
    if not isinstance(record, dict) or record.keys() != expected:
        raise ValueError(f"Invalid fields in {label}")


def target(data):
    fields(data, {"groups", "users"}, "request")
    groups = set(names(data["groups"], "Groups"))
    users = data["users"]
    if not isinstance(users, dict):
        raise ValueError("Users must be an object keyed by username")
    names(list(users), "Users")
    for name, item in users.items():
        fields(item, {"primary", "supplementary", "shell"}, f"user {name}")
        extra = set(names(item["supplementary"], "Supplementary groups"))
        if item["shell"] not in SHELLS:
            raise ValueError(f"{name}: shell is not an approved lab option")
        if (not isinstance(item["primary"], str) or item["primary"] not in groups
                or not extra <= groups or item["primary"] in extra):
            raise ValueError(f"{name}: groups must be declared and cannot repeat the primary group")
    return groups, users


def ids(mapping, label):
    if any(type(value) is not int or not MIN_ID <= value <= MAX_ID for value in mapping.values()):
        raise ValueError(f"{label} must be in {MIN_ID}–{MAX_ID}")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError(f"{label} contain a collision")


def previous(data):
    fields(data, {"schema", "groups", "users"}, "state")
    if data["schema"] != "linux-lab-registry-v1":
        raise ValueError("State is not a lab registry")
    groups, users = data["groups"], data["users"]
    if not isinstance(groups, dict) or not isinstance(users, dict):
        raise ValueError("Invalid state registry")
    target({"groups":list(groups), "users": {
        name: {key:value for key,value in user.items() if key != "uid"} if isinstance(user, dict)
        else user for name,user in users.items()
    }})
    for item in users.values():
        fields(item, {"primary","supplementary","shell","uid"}, "stored user")
    ids(groups,"GIDs")
    ids({key:user["uid"] for key,user in users.items()},"UIDs")
    return dict(groups), dict(users)


def free(existing):
    used = set(existing)
    return (value for value in range(MIN_ID, MAX_ID + 1) if value not in used)


def build(request, state):
    groups, requested = target(request)
    known, users = previous(state)
    if len(groups | known.keys()) > 500 or len(requested.keys() | users.keys()) > 500:
        raise ValueError("Combined registry cannot exceed 500 users or 500 groups")
    fresh_groups = free(known.values())
    fresh_users = free(user["uid"] for user in users.values())
    result = {"create_groups": [], "create_users": [], "unchanged_users": [], "conflicts": []}
    for name in sorted(groups - known.keys()):
        known[name] = next(fresh_groups)
        result["create_groups"].append(name)
    for name, user in sorted(requested.items()):
        specification = dict(user, supplementary=sorted(user["supplementary"]))
        if name in users:
            saved = users[name]
            normalized = {key:value for key,value in saved.items() if key != "uid"}
            normalized["supplementary"] = sorted(normalized["supplementary"])
            if normalized == specification:
                result["unchanged_users"].append(name)
            else:
                result["conflicts"].append({"user":name,"reason":"Existing account differs; no change was made"})
        else:
            users[name] = dict(specification, uid=next(fresh_users))
            result["create_users"].append(name)
    result["retained_unlisted_users"] = sorted(users.keys() - requested.keys())
    return result, {"schema":"linux-lab-registry-v1", "groups":known, "users":users}


def write_new(path, state):
    payload = (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if len(payload) > MAX_BYTES:
        raise ValueError("Output exceeds 512 KiB")
    with path.open("xb") as out:
        try:
            out.write(payload)
            out.flush()
        except BaseException:
            out.close()
            path.unlink(missing_ok=True)
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("plan","apply"))
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--state", type=Path, help="Existing lab registry, read-only")
    parser.add_argument("--output", type=Path, help="New lab registry (apply only)")
    args = parser.parse_args(argv)
    try:
        if (args.operation == "apply") != (args.output is not None):
            raise ValueError("Provide an output file only for apply")
        original = read(args.state) if args.state else {
            "schema":"linux-lab-registry-v1", "groups":{}, "users":{}
        }
        report, registry = build(read(args.request), original)
        if args.operation == "apply" and not report["conflicts"]:
            write_new(args.output, registry)
            report["saved_to"] = str(args.output)
        report["system_modified"] = False
    except (ValueError, OSError, RecursionError, StopIteration) as exc:
        print(f"linux-lab-provisioning: {exc}",file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report["conflicts"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
