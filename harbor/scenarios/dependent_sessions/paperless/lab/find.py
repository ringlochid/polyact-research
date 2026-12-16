#!/usr/bin/env python3
"""Asks a paperless instance through its REST API, in process (no web server): prints how many documents or tags a
request finds and their titles or names. Run from /app/src with the instance's PAPERLESS_ variables set.

    find.py <path with query>...        for example  "/api/documents/?title__icontains=müller"
"""
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paperless.settings")
import django  # noqa: E402

django.setup()
from django.contrib.auth.models import User  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

user, _ = User.objects.get_or_create(username="lab", defaults={"is_superuser": True, "is_staff": True})
client = APIClient()
client.force_authenticate(user)
for path in sys.argv[1:]:
    response = client.get(path, HTTP_HOST="localhost")
    if response.status_code != 200:
        print("%s -> HTTP %d %s" % (path, response.status_code, str(response.content[:120])))
        continue
    results = response.json()["results"]
    print("%s -> %d: %s" % (path, len(results), [r.get("title", r.get("name")) for r in results]))
