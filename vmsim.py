'''
Virtual Memory Simulation
Mitchell Deevers
'''

from collections import defaultdict, deque
from dataclasses import dataclass
import argparse
import random
import re

EVENTPATTERN = re.compile(r"\s*([ILSM])\s+([a-z0-9]+),\s*(\d+)")


@dataclass
class PTEntry:
    '''A PTEntry object representing an entry in the page table.
    '''
    address:str
    asr:int # Accesses since refreshed
    referenced:bool = False
    valid:bool = False
    dirty:bool = False


class PageTable(dict):
    '''This class is the page table with a dictionary as its super class storing
    references to PTEntries.
    '''

    def __init__(self, max_cap:int, alg:str, refresh:int|None, plan:list[str]|None) -> None:
        self.summary = {'accesses': 0, 'faults': 0, 'writes': 0}
        self.alg = alg
        self.max_cap = max_cap
        self.cap = 0

        # For NRU
        self.refresh = refresh

        # Omnipotence for OPT
        self.plan = plan
        self.future = defaultdict(deque)
        # Map address reference line indices to every address to quickly find upcoming index
        if self.plan and (self.alg == 'opt'):
            for index, address in enumerate(self.plan):
                self.future[address].append(index)

        # For CLOCK
        self.clock_pos = 0

        super().__init__()


    def query_and_log(self, event_context:tuple[str,str,int], children:list[str]) -> None:
        '''Queries the table with a new event, where it will be hit or inserted with
        eviction handling. The load, store, and modify events update the event fields here.
        '''
        # First, if running OPT, pop the oldest index from this address's future reference mappings
        if self.alg == 'opt':
            self.future[event_context[1]].popleft()

        result = self[event_context[1]] # Override getitem, eviction handles then sets

        if self.alg == 'nru':
            self._refresh() # For NRU: Update num accesses since refresh for each page

        # Reference bit is updated in getitem override, process child events
        result.referenced = True
        self.summary['accesses'] += 1
        for child in children:
            self.summary['accesses'] += 1
            if child[0] == 'L':
                result.referenced = True
            if child[0] == 'S':
                result.referenced = True
                result.dirty = True
            if child[0] == 'M':
                result.referenced = True
                result.dirty = True


    def __getitem__(self, key:str) -> PTEntry:
        '''Attemps to access a page in table and return it, if no hit, call the
        seitem override to handle an eviction.
        '''
        try:
            entry = super().__getitem__(key)
            print('hit')
        except (KeyError): # Miss
            self.summary['faults'] += 1
            entry = PTEntry(key, 0)
            self[key] = entry # setitem override call
        finally:
            return entry


    def __setitem__(self, key:str, value:PTEntry) -> None:
        '''Limits capacity of table by calling appropriate eviction algorithm, otherwise
        PTEntry is inserted and current capacity is updated.
        '''
        if self.cap >= self.max_cap:
            # Table is at max capacity, handle eviction
            match self.alg:
                case 'opt':   self._do_opt()
                case 'clock': self._do_clock()
                case 'rand':  self._do_rand()
                case 'nru':   self._do_nru()
                case '_':     return
        else:
            print('page fault - no eviction')

        super().__setitem__(key, value)
        value.valid = True
        self.cap += 1


    def _do_opt(self) -> None:
        '''Optimal page eviction, evicts pages never useful in future, or useful furthest
        in the future
        '''
        future = self.future
        furthest = -1
        evict = None

        for address in self:
            i_q = future[address]
            if not i_q:
                # Address has no future references, evict it
                evict = address
                break

            nearest_i = i_q[0] # nearest reference index
            if nearest_i > furthest:
                furthest = nearest_i
                evict = address # Address useful furthest in future

        # Backup, just pick one if selection somehow failed
        if evict is None:
            self._do_rand()
            return

        self._evict(evict)


    def _do_clock(self) -> None:
        '''Clock eviction algorithm that remembers its place. Referenced pages are
        second-chanced and are stripped of their reference and the first unreferenced is evicted.
        '''
        pages = list(self.keys())
        evict = super().__getitem__(
            pages[self.clock_pos]
        )

        while evict.referenced:
            evict.referenced = False # Second chance
            self.clock_pos = (self.clock_pos + 1) % self.cap

            # Clock hand moves on to next page
            evict = super().__getitem__(
                pages[self.clock_pos]
            )

        # Backup, just pick one if selection somehow failed
        if evict is None:
            self._do_rand()
            return

        self._evict(evict.address)


    def _do_rand(self) -> None:
        '''Random page eviction from table.
        '''
        evict = super().__getitem__(
            list(self.keys())[random.randint(0, self.cap - 1)]
        )

        self._evict(evict.address)


    def _do_nru(self) -> None:
        '''Not Recently Used page eviction, finds either perfect candidate, or first
        occurance of each preference class and evicts the page of maximum preference.
        '''
        evict = None
        class_1 = None
        class_2 = None
        class_3 = None
        class_4 = None

        for address in self:
            candidate = super().__getitem__(address)

            # Most preferred eviction
            if not candidate.referenced and not candidate.dirty:
                class_1 = address
                break

            # Second most preferred
            if not class_2 and not candidate.referenced and candidate.dirty:
                class_2 = address
                continue

            # Third most preferred
            if not class_3 and candidate.referenced and not candidate.dirty:
                class_3 = address
                continue

            # Last resort
            if not class_4 and candidate.referenced and candidate.dirty:
                continue

        # Pick the most preferred eviction
        evict = class_1 or class_2 or class_3 or class_4

        # Backup, just pick one if selection somehow failed
        if evict is None:
            self._do_rand()
            return

        self._evict(evict)


    def _evict(self, address:str) -> None:
        '''Simulates updates to the V,R,D bits of the evicted page, deletes it from
        the PageTable and reduces the PT capacity to allow for insertion.
        '''
        if address not in self:
            return
        entry = super().__getitem__(address)
        entry.valid = False

        if entry.dirty:
            print('page fault - evict dirty')
            entry.dirty = False
            self.summary['writes'] += 1
        else:
            print('page fault - evict clean')

        del self[address]
        self.cap -= 1


    def _refresh(self) -> None:
        '''Used by the NRU algorithm, updates the timer in each PTEntry for comparison
        with the refresh limit. Sets referenced to False if limit reached.
        '''
        for address in list(self.keys()):
            page = super().__getitem__(address)
            page.asr += 1

            if page.asr >= self.refresh:
                page.referenced = False
                page.asr = 0


def preprocess(filename:str) -> list[str]:
    '''Used by the OPT algorithm, parses through the trace file and makes a list out
    of the addresses of every memory access. This could probably all be done in the single
    parce_trace().
    '''
    plan = []
    with open(filename, 'r') as f:
        for line in f:
            if line[0] != 'I':
                continue
            e_context = match_event(line)
            if e_context is not None:
                plan.append(e_context[1])
    return plan


def match_event(line:str) -> tuple[str,str,int] | None:
    '''Makes a neat tuple out of a memory access line with regex pattern match.
    '''
    x = re.search(EVENTPATTERN, line)
    return None if x is None else (x.group(1), x.group(2), int(x.group(3)))


def parse_trace(filename:str, PT:PageTable) -> None:
    '''Parses the trace file and queries the PageTable on each memory access.
    '''
    event_types = "ISLM"
    with open(filename, 'r') as f:
        lines = iter(f)
        cur_line = next(lines, None)

        while cur_line is not None:
            cleaned = cur_line.lstrip()
            # Skip irrelevant lines
            if cleaned and cleaned[0] in event_types:
                e_context = match_event(cur_line)

                if e_context is not None:
                    # Look ahead for related events
                    next_line = next(lines, None)
                    child_events = []

                    while next_line is not None and next_line[0] == ' ':
                        child_events.append(next_line.strip())
                        next_line = next(lines, None)

                    # Query table with event
                    PT.query_and_log(e_context, child_events)

                    # Continue from first non-child line
                    cur_line = next_line
                    continue

            # No event match on line
            cur_line = next(lines, None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('-n', '--numframes', type=int, required=True)
    parser.add_argument('-a', '--algorithm', type=str, required=True, choices=['opt', 'clock', 'rand', 'nru'])
    parser.add_argument('-r', '--refresh', type=int, required=False)
    parser.add_argument('tracefile', type=str)
    args = parser.parse_args()

    if args.algorithm == 'nru' and args.refresh is None:
        exit()

    plan = None if args.algorithm != 'opt' else preprocess(args.tracefile)

    PT = PageTable(max_cap=args.numframes, alg=args.algorithm, refresh=args.refresh, plan=plan)
    parse_trace(filename=args.tracefile, PT=PT)

    print(
        f"Algorithm: {args.algorithm}\n" +
        f"Number of frames:       {args.numframes}\n" +
        f"Total memory accesses:  {PT.summary['accesses']}\n" +
        f"Total page faults:      {PT.summary['faults']}\n" +
        f"Total writes to disk:   {PT.summary['writes']}"
    )