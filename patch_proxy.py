"""Apply the local proxy patch to the TradingView client.

The VM egress proxy requires HTTP CONNECT; the upstream library does
not support proxies. Run after every npm install.
"""

import pathlib

path = pathlib.Path(__file__).parent / (
    "node_modules/@mathieuc/tradingview/src/client.js")
source = path.read_text()
if "HttpsProxyAgent" not in source:
    source = source.replace(
        "const WebSocket = require('ws');",
        "const WebSocket = require('ws');\n"
        "const { HttpsProxyAgent } = require('https-proxy-agent');")
    source = source.replace(
        "origin: 'https://www.tradingview.com',",
        "origin: 'https://www.tradingview.com',\n"
        "      agent: process.env.https_proxy"
        " ? new HttpsProxyAgent(process.env.https_proxy) : undefined,")
    path.write_text(source)
    print("patched")
else:
    print("already patched")
