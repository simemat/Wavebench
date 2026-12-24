With normal float and mix of mostly std list and some numpy array: 
0-1000 with 10000 samples. start:  2026-12-21 12:15:10.132451
end:  2026-12-21 12:15:21.278469
run time:  0:00:11.146018

With numpy float64 and numpy arrays:
0-1000 with 1000 samples per second. start:  2026-12-21 12:51:14.742953
end:  2026-12-21 12:51:23.403559
run time:  0:00:08.660606

With numpy float64 and numpy arrays and block_size=10000:
0-1000 with 1000 samples per second. start:  2026-12-21 12:52:54.743015
end:  2026-12-21 12:52:59.084866
run time:  0:00:04.341851

With preallocating total size of series arrays:
0-1000 with 1000 samples per second. start:  2026-12-22 10:46:48.897145
end:  2026-12-22 10:46:49.373902
run time:  0:00:00.476757
