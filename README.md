# Virtual Memory Simulation

This is a project submission for my Principles of Operating Systems course.

Memory trace files are included, representing the instruction, load, store, and
modify simulated memory operations.

It demonstrates page table entry referencing and modification, and eviction
upon reaching capacity. The page eviction algorithm is selected through an
argument, supported are: Opt (optimum eviction, baseline for comparison),
Rand (random page), Clock (modified second change eviction), NRU (not recently used or
modified candidate precedence).

Results include the number of memory accesses made, number of page faults, and
number of writes to disk.

`python3 vmsim.py –n <numframes> -a <opt|clock|rand|nru> [-r <refresh>] <tracefile>`

Requirements: python standard library, tested on 3.11.2