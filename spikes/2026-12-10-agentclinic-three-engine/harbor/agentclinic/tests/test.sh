#!/bin/bash

set +e
python3 ../tests/grade.py
grade=$?

if [ "$grade" -eq 0 ]; then
  echo 1 > ../logs/verifier/reward.txt
else
  echo 0 > ../logs/verifier/reward.txt
fi
