#!/bin/sh
# rebuild the procedural cars on legion's GPU box and bring the results back:
#   tools/cars_on_legion.sh            carforge -> prep_cars -> contact sheets, then build/cars.npz + runs/cars/*.png here
#   tools/cars_on_legion.sh minivan    same, but only rebuild that car's glb first (prep still packs all eight)
set -e
HOST=${LEGION:-showrig-worker}
REMOTE=Projects/OutOnParole
BLENDER=${LEGION_BLENDER:-'~/opt/blender-5.3/blender'}
cd "$(dirname "$0")/.."
rsync -a tools/ "$HOST:$REMOTE/tools/"
ssh "$HOST" "cd ~/$REMOTE && B=$BLENDER &&
  \$B -b --python tools/carforge.py -- $* 2>&1 | grep -E '^(sedan|compact|hatchback|wagon|minivan|pickup|suv|offroad) |Error|Traceback' &&
  \$B -b --python tools/prep_cars.py 2>&1 | grep -E '^(sedan|compact|hatchback|wagon|minivan|pickup|suv|offroad) |Error|Traceback' &&
  \$B -b --python tools/carforge_preview.py -- runs/cars 2>&1 | grep -E 'wrote|Error|Traceback'"
mkdir -p build runs/cars raw/cars
scp -q "$HOST:$REMOTE/build/cars.npz" build/
scp -q "$HOST:$REMOTE/runs/cars/cars_*.png" runs/cars/
scp -q "$HOST:$REMOTE/raw/cars/car_*.glb" raw/cars/
echo "build/cars.npz and runs/cars/cars_{front,rear}.png updated"
