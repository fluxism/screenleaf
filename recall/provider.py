"""Stateless provider worker. Receives just the authorized payload on stdin."""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def check_connection(client, endpoint, headers):
    req = urllib.request.Request(endpoint + "/models", headers=headers)
    try:
        with client.open(req, timeout=10) as response:
            result = json.loads(response.read(2_000_000))
        if isinstance(result, dict) and isinstance(result.get("data"), list):
            return {"connected": True}
    except urllib.error.HTTPError as e:
        reason = {
            401: "Check your API key.",
            403: "Check permission to list models.",
            404: "Check the API base URL and support for /models.",
            429: "Check your rate limit or quota.",
        }.get(e.code, "Check the provider and API base URL.")
        return {"error": f"HTTP {e.code} · {reason}"}
    except TimeoutError:
        return {"error": "Connection timed out. Check the base URL and network."}
    except OSError:
        return {
            "error": "Could not reach the provider. Check the network and HTTPS address."
        }
    except ValueError:
        pass
    return {"error": "Expected a model list. Check the API base URL."}


def run(p):
    endpoint = p["endpoint"].rstrip("/")
    local = p.get("local")
    if local:
        endpoint = "http://127.0.0.1:11434/api"
    elif not endpoint.startswith("https://"):
        raise ValueError("Cloud endpoints require HTTPS")
    headers = {"Content-Type": "application/json"}
    anthropic = urllib.parse.urlsplit(endpoint).hostname == "api.anthropic.com"
    if anthropic:
        headers["x-api-key"] = p["key"]
        headers["anthropic-version"] = "2023-06-01"
    elif not local:
        headers["Authorization"] = "Bearer " + p["key"]
    client = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
    if p.get("check"):
        return check_connection(client, endpoint, headers)
    text = p["prompt"]
    images = p.get("images", [])
    model = p["model"]
    if p.get("embed"):
        if endpoint != "https://api.openai.com/v1":
            raise ValueError("Choose OpenAI for embeddings")
        url = endpoint + "/embeddings"
        body = dict(model=model, input=text, dimensions=512)
    elif local:
        url = endpoint + "/chat"
        body = dict(
            model=model,
            stream=False,
            messages=[dict(role="user", content=text, images=images)],
        )
    elif endpoint == "https://api.openai.com/v1":
        url = endpoint + "/responses"
        parts = [dict(type="input_text", text=text)] + [
            dict(type="input_image", image_url="data:image/webp;base64," + b)
            for b in images
        ]
        body = dict(
            model=model,
            input=[dict(role="user", content=parts)],
            store=False,
            max_output_tokens=3000,
        )
    elif anthropic:
        url = endpoint + "/messages"
        parts = [dict(type="text", text=text)] + [
            dict(
                type="image",
                source=dict(type="base64", media_type="image/webp", data=b),
            )
            for b in images
        ]
        body = dict(
            model=model, max_tokens=3000, messages=[dict(role="user", content=parts)]
        )
    else:
        url = endpoint + "/chat/completions"
        content = [dict(type="text", text=text)] + [
            dict(type="image_url", image_url=dict(url="data:image/webp;base64," + b))
            for b in images
        ]
        body = dict(
            model=model,
            messages=[dict(role="user", content=content if images else text)],
        )
    req = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with client.open(req, timeout=100) as r:
        result = json.loads(r.read(8_000_000))
    if "data" in result and p.get("embed"):
        return dict(
            text=result["data"][0]["embedding"],
            input=result["usage"]["total_tokens"],
            output=0,
        )
    if "output" in result:
        ans = "\n".join(
            c["text"]
            for m in result["output"]
            for c in m.get("content", [])
            if c.get("type") == "output_text"
        )
    elif "choices" in result:
        ans = result["choices"][0]["message"]["content"]
    elif "content" in result:
        ans = result["content"][0]["text"]
    else:
        ans = result["message"]["content"]
    u = result.get("usage", {})
    if not ans:
        raise ValueError("Empty answer")
    return dict(
        text=ans,
        input=u.get("input_tokens", u.get("prompt_tokens", 0)),
        output=u.get("output_tokens", u.get("completion_tokens", 0)),
    )


if __name__ == "__main__":
    try:
        print(json.dumps(run(json.load(sys.stdin))))
    except urllib.error.HTTPError as e:
        print(
            json.dumps(
                {"error": f"Provider HTTP {e.code}. Check key, quota and model."}
            )
        )
    except Exception as e:
        print(json.dumps({"error": "Provider failure: " + type(e).__name__}))
