#!/bin/bash

# Keep the existing entry point for providers and user scripts.
exec python3 /etc/openvpn/modifyConfig.py "$@"
