#!/bin/bash
# ask.sh <pid> <request text> <shot-name>: AX-01 mode, send one request, wait, screenshot. Aborts before typing if the request box is missing.
D=~/axiom-studio-build/studio-005/tools/axdrive; P=$1
$D raise $P >/dev/null; $D press $P AXButton "Analysis" >/dev/null; sleep 1.2
$D press $P AXRadioButton "AX-01" 0 >/dev/null; sleep 1
$D dump $P 60 | grep -q "AXTextArea \[Request" || { echo "ABORT: no request box"; exit 9; }
$D focus $P AXTextArea "Request" >/dev/null; sleep 0.3
$D hkey $P 0 cmd >/dev/null; sleep 0.2; $D hkey $P 51 >/dev/null; sleep 0.2
$D htype $P "$2" >/dev/null; sleep 0.6
S=$(python3 -c 'import time;print(time.time())')
$D press $P AXButton "Ask AX-01"
for i in $(seq 1 30); do sleep 1; $D dump $P 60 | grep -q -E "Run analysis|AXStaticText \[(Clarif|Rejected|Reject|AX-01 (asks|needs|could))" && break; done
echo "wait_s=$(python3 -c "import time;print(round(time.time()-$S,1))")"
sleep 1; ~/axiom-studio-build/studio-005/tools/shot.sh $P ~/axiom-final-work/r6/$3.png
