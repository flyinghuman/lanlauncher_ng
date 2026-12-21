#!/bin/sh
# A random desktop background of the image at every login (original artwork, CC0, see the LICENSE.txt next to it).
folder=/usr/share/wallpapers/llng
file="$(ls "$folder"/*.jpg 2>/dev/null | shuf -n 1)"
[ -n "$file" ] || exit 0
# The desktop may still be starting: try for a while.
for _ in 1 2 3 4 5 6 7 8 9 10; do
    plasma-apply-wallpaperimage "$file" >/dev/null 2>&1 && exit 0
    sleep 2
done
exit 0
