CC ?= gcc
CFLAGS ?= -std=c99 -O2 -Wall -Wextra -Wpedantic

test_host: test_host.c fall_detector.c fall_detector.h
	$(CC) $(CFLAGS) -o $@ test_host.c fall_detector.c -lm

../data/vectors_50hz.csv:
	cd .. && python3 evaluate.py --n 50 --export data/vectors_50hz.csv

test: test_host ../data/vectors_50hz.csv
	./test_host ../data/vectors_50hz.csv

clean:
	rm -f test_host

.PHONY: test clean
