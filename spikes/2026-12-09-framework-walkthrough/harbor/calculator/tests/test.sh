#!/bin/bash

set +e
cmp -s /app/calculator.test.js /tests/calculator.test.js
unchanged=$?
node --test /app/calculator.test.js
tests=$?

if [ "$unchanged" -eq 0 ] && [ "$tests" -eq 0 ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
