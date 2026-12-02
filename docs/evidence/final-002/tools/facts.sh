#!/bin/bash
D=~/axiom-studio-build/studio-005/tools/axdrive
$D dump $1 60 | sed -E 's/ @[0-9,-]+ [0-9]+x[0-9]+//' | awk '/Proposed by$|\[Proposed by\]/{f=1} f&&/AXStaticText|CodeStyleGroup/{gsub(/^ +/,"");print} /\[Policy\]/{if(f) exit}' | grep -v -E "^AXStaticText \[(Rows are used|Rows with)" | sed -E 's/AXStaticText \[(.*)\]/\1/; s/AXGroup\/AXCodeStyleGroup \[(.*)\]/#\1/' | cut -c1-90 | tr '\n' '|'; echo
