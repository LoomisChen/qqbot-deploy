#!/bin/sh
I=micuks/waylay:0.4.3
docker run --rm --entrypoint /bin/sh $I -c 'id; echo HOME=$HOME; ls -la /home/node | head; echo ---; ls -ld /home/node/.config 2>/dev/null; ls -la /home/node/.config 2>/dev/null | head'
echo
echo "=== free mem / docker df ==="
free -m | head -2
docker system df
