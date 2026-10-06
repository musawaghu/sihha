#!/bin/sh
# When the experiment exits, copy its numbers-only output to the serial console
# (readable with get-serial-port-output) and shut down so the GPU stops billing.
until [ -f /home/musawaghu/sihha/EXP_EXIT ]; do sleep 30; done
sudo sh -c 'echo "SIHHA-EXP-BEGIN exit=$(cat /home/musawaghu/sihha/EXP_EXIT)" > /dev/ttyS0; cat /home/musawaghu/sihha/exp.txt > /dev/ttyS0; echo SIHHA-EXP-END > /dev/ttyS0'
sleep 10
sudo shutdown -h now
