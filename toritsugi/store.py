from __future__ import annotations

import fcntl
import hashlib
import json
import os
import time
from pathlib import Path

from .state import new_state, normalize


class Conflict(Exception):
    pass


class FileStore:
    def __init__(self, path):
        self.path = Path(path)

    def get(self):
        if not self.path.exists():
            return normalize(new_state()), None
        raw = self.path.read_bytes()
        return normalize(json.loads(raw)), hashlib.sha256(raw).hexdigest()

    def put(self, state, etag):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = self.path.with_suffix(".lock")
        with open(lock, "w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            current = hashlib.sha256(self.path.read_bytes()).hexdigest() if self.path.exists() else None
            if current != etag:
                raise Conflict("state changed")
            data = json.dumps(state, ensure_ascii=False, indent=1).encode()
            tmp = self.path.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as out:
                out.write(data)
            os.replace(tmp, self.path)
            return hashlib.sha256(data).hexdigest()


class S3Store:
    def __init__(self, bucket, key="state.json", client=None):
        self.bucket, self.key = bucket, key
        if client is None:
            import boto3
            client = boto3.client("s3")
        self.s3 = client

    def get(self):
        try:
            obj = self.s3.get_object(Bucket=self.bucket, Key=self.key)
        except self.s3.exceptions.NoSuchKey:
            return normalize(new_state()), None
        return normalize(json.loads(obj["Body"].read())), obj["ETag"]

    def put(self, state, etag):
        condition = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
        try:
            result = self.s3.put_object(Bucket=self.bucket, Key=self.key, Body=json.dumps(state).encode(),
                                        ContentType="application/json", ServerSideEncryption="AES256", **condition)
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code")
            if code in ("PreconditionFailed", "ConditionalRequestConflict"):
                raise Conflict(code) from exc
            raise
        return result.get("ETag")


def update(store, change, attempts=5, sleep=time.sleep):
    for attempt in range(attempts):
        state, etag = store.get()
        result = change(state)
        try:
            store.put(state, etag)
            return result
        except Conflict:
            if attempt == attempts - 1:
                raise
            sleep(1 + attempt)
    raise Conflict("gave up")
