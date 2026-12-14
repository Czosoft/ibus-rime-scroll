CFLAGS ?= -O2 -Wall
PYTHON ?= /usr/bin/python3
PKGS = ibus-1.0 rime

ifdef DEV
MULTIARCH := $(shell $(CC) -print-multiarch)
CPPFLAGS += -I$(DEV)/include -I$(DEV)/include/ibus-1.0 -I$(DEV)/include/glib-2.0 -I$(DEV)/lib/$(MULTIARCH)/glib-2.0/include
LDLIBS += -l:libibus-1.0.so.5 -l:librime.so.1 -l:libgobject-2.0.so.0 -l:libglib-2.0.so.0
else
CPPFLAGS += $(shell pkg-config --cflags $(PKGS))
LDLIBS += $(shell pkg-config --libs $(PKGS))
endif

scroll-pinyin: scroll.c Makefile
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) $< -o $@ $(LDLIBS)

.PHONY: test
test: scroll-pinyin
	dbus-run-session -- $(PYTHON) test.py
