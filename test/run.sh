#!/bin/sh
# Runs the sketch in the simavr ATmega32U4 simulator, feeds it iBus data on
# Serial1 and checks the values it would send to the PC (taken from the debug
# output, redirected to Serial1 TX for the test build).
# Needs (Debian/Ubuntu): gcc-avr avr-libc arduino-core-avr arduino-mk simavr libsimavr-dev python3 git
set -e
cd "$(dirname "$0")"
mkdir -p build/libs build/sketch
[ -d build/libs/ArduinoJoystickLibrary ] || git clone -q --depth 1 https://github.com/MHeironimus/ArduinoJoystickLibrary build/libs/ArduinoJoystickLibrary
cp ../flysky-ibus-leonardo.ino build/sketch/sketch.ino
cat > build/sketch/Makefile <<MK
BOARD_TAG = leonardo
ARDUINO_DIR = /usr/share/arduino
ARDUINO_VERSION = 10819
USER_LIB_PATH = $(pwd)/build/libs
ARDUINO_LIBS = ArduinoJoystickLibrary
CPPFLAGS += -DDEBUG_OUTPUT=1 -DDEBUG_PORT=Serial1 -DDEBUG_INTERVAL_MS=0
include /usr/share/arduino/Arduino.mk
MK
make -s -C build/sketch >build/make.log 2>&1 || { cat build/make.log; exit 1; }
gcc -O2 -o build/harness harness.c -lsimavr
python3 tests.py build/sketch/build-leonardo/sketch_.elf
