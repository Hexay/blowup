"""Print the most-downloaded PyPI projects worth scanning. usage: pick_packages.py TOP_JSON COUNT

TOP_JSON is https://hugovk.github.io/top-pypi-packages/top-pypi-packages.min.json
"""
import json
import re
import sys

ALREADY_SCANNED = set("""rich wcwidth boltons bleach hpack markdown mistune markdown-it-py sqlparse html5lib jinja2 werkzeug packaging tomlkit pyparsing
lark parso h11 idna pypdf tabulate prettytable deepdiff tinycss2 xmltodict python-multipart feedparser sqlglot unidiff jmespath""".split())
# Compiled cores, network clients, type stubs, command line apps and plugins: nothing for a pure-Python input scan to find.
SKIP = re.compile(r"""^(types-|opentelemetry|google-|googleapis|grpc|nvidia|cuda|jupyter|langchain|langgraph|azure|aws|pytest-|mypy|pydantic-core|msal
|psycopg|opencv|pymupdf|polars|supabase|fastmcp|databricks|tree-sitter|pyobjc|backports|mypy-boto3|strands|proto-plus|.*-stubs$|.*-binary$|.*-bindings$)""", re.X)
SKIP_NAMES = set("""boto3 botocore s3transfer aiobotocore aioboto3 s3fs awscli awswrangler numpy pandas scipy pyarrow scikit-learn scikit-image matplotlib torch
transformers tokenizers safetensors datasets onnxruntime xgboost numba llvmlite tiktoken cryptography pyyaml cffi rpds-py orjson uvloop httptools greenlet
regex psutil grpcio ruff uv watchfiles hf-xet lxml pillow h5py shapely duckdb pip setuptools wheel pyright playwright modal ddtrace temporalio openai
anthropic litellm mcp claude-agent-sdk huggingface-hub sentry-sdk snowflake-connector-python kubernetes stripe datadog posthog pyspark py4j debugpy cython
nodeenv nodejs-wheel-binaries zstandard brotli lz4 xxhash mmh3 msgpack cbor2 bcrypt pynacl pyzmq pycryptodome pycryptodomex argon2-cffi ormsgpack
pyperclip pexpect ptyprocess watchdog gunicorn uvicorn docker testcontainers paramiko invoke virtualenv pre-commit tzdata certifi trove-classifiers
crashtest streamlit gradio tensorflow keras jax jaxlib cupy ray dask statsmodels nltk spacy av soundfile pbs-installer pypdfium2 text-unidecode
asyncpg psycopg pymssql pymongo redis kombu celery moto confluent-kafka clickhouse-connect redshift-connector weasyprint""".split())


def main(path, count):
    rows = [row["project"] for row in json.load(open(path, encoding="utf-8"))["rows"]]
    picked = [name for name in rows if name not in ALREADY_SCANNED | SKIP_NAMES and not SKIP.match(name)]
    print("\n".join(picked[:count]))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
