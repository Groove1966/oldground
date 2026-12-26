#!/bin/sh
node -e "const {fp}=require('/tmp/claude-0/s/786938536169/scratchpad/topo/nts.js');const [s,w,n,e]=fp('$1');console.log(((n-s)/((e-w)*Math.cos((n+s)/2*Math.PI/180))).toFixed(5))"
