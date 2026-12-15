# Linux User Provisioning Lab

Review a requested set of Linux-style accounts, memberships, and shells, then write a **new, isolated JSON registry** with assigned UIDs and GIDs. This is a safe local provisioning exercise: it does not create real OS users, run elevated commands, set passwords, or modify system account files. Python 3.10+.

```text
python provision_users.py plan --request roster.json
python provision_users.py apply --request roster.json --output registry.json
python provision_users.py plan --request roster.json --state registry.json
```

The first command previews two accounts and two groups. Apply assigns UID/GID values in the lab range and does not overwrite existing files. The final plan lists both users as unchanged. An existing account that differs from the requested configuration is a conflict, and unlisted accounts are retained. Exit **0** means success, **1** means conflicts, and **2** means invalid input or a file error. Use a local workspace you control and omit all credentials from roster files.

## Exercise

Copy the roster and add a new user with primary group `lab-monitoring`, no supplementary groups, and the no-login shell. Apply using the original registry as `--state` and a new filename as `--output`. Inspect the new user's UID and verify the previous registry stayed unchanged.

```text
python -m unittest discover -v
```
