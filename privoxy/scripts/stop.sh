#!/bin/bash
# Also stop an existing proxy if the environment file is missing or changed.
pkill -x privoxy || [[ $? == 1 ]]
