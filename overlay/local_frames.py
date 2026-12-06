"""Bound the private loopback wire below older LuaSocket UDP receive limits."""
import json

MAX_PACKET = 7000
MAX_SNAPSHOT = 60000
CHUNK = 3000  # JSON quoting can double a chunk; leave room for its envelope.


def datagrams(payload):
    if len(payload) <= MAX_PACKET:
        return [payload]
    data = json.loads(payload)
    if data.get("local_frames") != 1 or len(payload) > MAX_SNAPSHOT:
        small = {k: data[k] for k in ("v", "session", "id", "ew_token", "ew_request") if k in data}
        small.update(connected=False, ready=False, status={}, targets=[],
                     message="Update the native panel and relay together for local frames v1")
        return [json.dumps(small, ensure_ascii=True, separators=(",", ":")).encode("ascii")]
    body = payload.decode("ascii")
    count = (len(body) + CHUNK - 1) // CHUNK
    result = []
    for index in range(count):
        frame = {k: data[k] for k in ("v", "session", "id", "ew_token")}
        frame.update(kind="local_frame", part=index + 1, total=count, body=body[index*CHUNK:(index+1)*CHUNK])
        packet = json.dumps(frame, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        if len(packet) > MAX_PACKET:
            raise ValueError("Local frame exceeds packet budget")
        result.append(packet)
    return result
