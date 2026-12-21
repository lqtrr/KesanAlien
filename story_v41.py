"""Tiếng gõ thứ tư. The game drives triggers, time, controls and world effects."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


TEXT = json.loads(Path(__file__).with_suffix('.json').read_text(encoding='utf-8'))
CREW = ('Linh', 'Minh', 'An')
PODS = tuple(name.lower() for name in CREW)
HEAL_THRESHOLD, HEAL_AMOUNT = 30, 35
STORY_MARKERS = set(TEXT['scenes']) | {'lamp', 'radio_dock', 'radio_lab', 'radio_distress'}


STORY_MARKERS.update(f'relay_{i}_{n}' for i in range(2) for n in range(4))
STORY_MARKERS.update({'portal_0', 'portal_1'})
STORY_MARKERS.update(f'memory_{i}' for i in range(5))


def _pod(index):
    return f'0{index + 1} {CREW[index]}'


@dataclass
class Story:
    opening: str | None = None
    power: str | None = None
    crew: list[bool] = field(default_factory=lambda: [False] * len(CREW))
    seen: list[str] = field(default_factory=list)
    journal: list[str] = field(default_factory=list)
    clue: bool = False
    gate_open: bool = False
    ambush: bool = False
    arena: bool = False
    heal_used: bool = False
    block_used: bool = False
    signal: str | None = None
    return_to: int | None = None

    @property
    def fan(self):
        return self.power == 'fan' or (self.power == 'scan' and self.crew[0])

    @property
    def scan(self):
        return self.power == 'scan' or (self.power == 'fan' and self.crew[0])

    @property
    def missing(self):
        return [i for i, saved in enumerate(self.crew) if not saved]

    @property
    def replay_chapter(self):
        return 0 if not self.crew[0] or all(self.crew) else 1

    @property
    def lamp_answered(self):
        return 'lamp' in self.seen

    def answer_lamp(self) -> list[str]:
        """The light opens a private channel to An, even while her pod is shut."""
        if self.lamp_answered or self.signal or self.arena:
            return []
        self.seen.append('lamp')
        lines = list(TEXT['pages']['lamp'])
        self._log(*lines, TEXT['journal']['lamp'])
        return lines

    def scene(self, key):
        """Read-only prompt. Arena option 0 enters directly if all pods are open."""
        template = TEXT['scenes'][key]
        labels = TEXT['labels']
        params = {}
        choices = list(template['choices'])
        hints = list(template['hints'])
        lines = template['lines']
        if key in PODS and key in self.seen and not self.crew[PODS.index(key)]:
            lines = TEXT['revisit'][key]
        elif key == 'an' and self.lamp_answered:
            lines = TEXT['revisit']['lamp']
        elif key == 'power':
            params['capacity'] = labels['backup' if self.crew[0] else 'single']
            if self.crew[0]:
                hints = list(TEXT['priority'])
        elif key == 'gate':
            params['linh_reply'] = labels['near' if self.crew[0] else 'far']
        elif key == 'arena':
            missing = ', '.join(_pod(i) for i in self.missing)
            if missing:
                # A sister asks for the other. Reunited, they ask for the doctor.
                appeal = {(True, False): 'find_an', (False, True): 'find_linh',
                          (True, True): 'find_minh', (False, False): 'promise'}[self.crew[0], self.crew[2]]
                roster = labels['missing'].format(pods=missing)
            else:
                roster, appeal = labels['all'], 'together'
                choices, hints = choices[1:], hints[1:]
            params.update(count=sum(self.crew), roster=roster, appeal=labels[appeal])
        elif key == 'signal':
            thanks = {(True, True): 'both', (True, False): 'minh',
                      (False, True): 'an', (False, False): 'quiet'}[self.heal_used, self.block_used]
            params['thanks'] = TEXT['aftermath'][thanks]
        return dict(title=template['title'].format(**params), choices=choices, hints=hints,
                    lines=[line.format(**params) for line in lines])

    def _log(self, *lines):
        for line in lines:
            if line not in self.journal:
                self.journal.append(line)

    def travel(self, x: float) -> list[str]:
        """Return each in-world radio beat once, including across checkpoint reloads."""
        if self.signal or self.arena or self.return_to is not None:
            return []
        cues = TEXT['travel']
        if 330 <= x < 940 and 'linh' not in self.seen:
            key = 'dock'
        elif 1580 <= x < 2300 and self.power is None:
            key = 'lab'
        elif 3650 <= x < 4140 and self.gate_open and 'an' not in self.seen:
            key = 'distress'
        else:
            return []
        # V4.1 saved the first translated line as the radio marker. Keep reading
        # those saves, but do not couple future checkpoints to localized copy.
        marker = 'radio_' + key
        if marker in self.seen or cues[key][0] in self.journal or TEXT['legacy'][key] in self.journal:
            return []
        self.seen.append(marker)
        lines = list(cues[key])
        if key == 'lab':
            lines.append(cues['answered' if self.lamp_answered else 'backup' if self.crew[0] else 'alone'])
        elif key == 'distress':
            lines.append(cues['witness' if self.crew[1] else 'warning'])
        self._log(*lines)
        return lines

    def record_clue(self):
        """The lab monitor supplies the clue once, even on a route without Minh."""
        if self.clue:
            return []
        self.clue = True
        pages = [list(TEXT['pages'][(self.opening or 'skip') + '_clue'])]
        if not self.crew[1]:
            pages.append(list(TEXT['pages']['wave']))
        for page in pages:
            self._log(*page)
        return pages

    def choose(self, key, index=0, skip=False):
        """Commit a decision once. Consume rescue and warp indices as events, including 0."""
        pages = []
        result = dict(changed=False, pages=pages, rescue=None, warp=None, cue='')
        if self.signal or (self.arena and key != 'signal'):
            return result
        if skip and key not in ('intro', 'power', 'signal'):
            return result
        if key in PODS:
            if self.crew[PODS.index(key)] or (index == 1 and key in self.seen and self.return_to is None):
                return result
        elif key in self.seen:
            return result
        if key == 'arena' and self.return_to is not None:
            return result
        scene = self.scene(key)
        if skip:
            index = int(key == 'signal')
        if type(index) is not int or not 0 <= index < len(scene['choices']):
            raise ValueError(f'Unknown choice {key} / {index}')
        result['changed'] = True
        if key != 'arena' or not self.missing or index == 1:
            if key not in self.seen:
                self.seen.append(key)
        if key == 'intro' and skip:
            self.opening = 'skip'
            self._log(TEXT['journal']['intro_skip'])
            return result
        self._log(*scene['lines'], scene['title'] + ' · ' + scene['choices'][index])

        def show(*names):
            for name in names:
                lines = list(TEXT['pages'][name])
                pages.append(lines)
                self._log(*lines)

        if key == 'intro':
            self.opening = ('reply', 'listen')[index]
            result['cue'] = self.opening
            show(self.opening, 'dock')
        elif key in PODS:
            i = PODS.index(key)
            if i == self.return_to:
                self.return_to = None
            if index == 1:
                self._log(TEXT['labels']['defer'].format(pod=_pod(i)))
                if key == 'minh':
                    pages.extend(self.record_clue())
            else:
                self.crew[i] = True
                result.update(rescue=i, cue='rescue')
                if key == 'linh':
                    show('linh')
                    if self.crew[2]:
                        show('sisters')
                    else:
                        show('breaker')
                    if self.power:
                        show('both')
                elif key == 'minh':
                    if not self.clue:
                        result['cue'] = (self.opening or 'skip') + '_clue'
                    pages.extend(self.record_clue())
                    show('minh')
                else:
                    show('sisters' if self.crew[0] else 'an')
        elif key == 'power':
            self.power = ('fan', 'scan')[index]
            result['cue'] = self.power
            show('default_fan' if skip else self.power)
            if self.crew[0]:
                show('both')
        elif key == 'gate':
            pages.extend(self.record_clue())
            self.ambush = index == 0
            self.gate_open = True
            result['cue'] = 'gate'
            show('checked' if self.ambush else 'direct')
        elif key == 'arena':
            if self.missing and index == 0:
                self.return_to = self.missing[-1]
                result['warp'] = self.return_to
                self._log(TEXT['labels']['return'].format(pod=_pod(self.return_to)))
            else:
                self.arena = True
                result['cue'] = 'transmitter'
                show('transmitter', 'arena_' + (self.opening or 'skip'))
        elif key == 'signal':
            self.signal = ('sent', 'skip')[index]
            self._log(TEXT['journal']['won'])
            if not skip:
                show('sent' if self.signal == 'sent' else 'silent')
            self._log(*self.ending())
            result['cue'] = 'ending'
        return result

    def finish_repair(self) -> list[list[str]]:
        """Resume the family story once the relay is safe, including retries."""
        if not self.crew[0]:
            return []
        names = ['restored_late', 'sisters'] if self.crew[2] else ['restored', 'breaker']
        if self.power:
            names.append('both')
        pages = [list(TEXT['pages'][name]) for name in names]
        for page in pages:
            self._log(*page)
        return pages

    def heal(self, hp):
        if self.arena and not self.signal and self.crew[1] and not self.heal_used and 0 < hp <= HEAL_THRESHOLD:
            self.heal_used = True
            self._log(TEXT['journal']['heal'])
            return HEAL_AMOUNT
        return 0

    def block_summon(self):
        if self.arena and not self.signal and self.crew[2] and not self.block_used:
            self.block_used = True
            self._log(TEXT['journal']['blocked'])
            return True
        return False

    def mission(self, x):
        missions = TEXT['missions']
        if self.signal:
            return missions['done']
        if self.arena:
            return missions['boss']
        if self.return_to is not None:
            i = self.return_to
            return missions['return'].format(name=CREW[i], number=i + 1)
        if x < 1170 and 'linh' not in self.seen:
            return missions['dock']
        if x < 2430 and self.power is None:
            return missions['power']
        if x < 2870 and 'minh' not in self.seen:
            return missions['minh']
        if not self.gate_open and x < 3330:
            return missions['gate']
        if x < 4370 and 'an' not in self.seen:
            return missions['an']
        return missions['arena']

    def ending(self):
        count = sum(self.crew)
        branch = 'all' if count == len(CREW) else 'some' if count else 'alone'
        aboard = ', '.join(name for i, name in enumerate(CREW) if self.crew[i])
        missing = ', '.join(_pod(i) for i in self.missing)
        response = TEXT['responses']['sent' if self.signal == 'sent' else 'silent']
        memory = TEXT['memories']['lamp' if self.lamp_answered else self.opening or 'skip']
        return [line.format(count=count, aboard=aboard, missing=missing, memory=memory, **response)
                for line in TEXT['endings'][branch]]

    @staticmethod
    def failure(cause):
        return list(TEXT['failures'].get(cause, TEXT['failures']['contact']))

    def snapshot(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        """Validate persisted choices and restore without dispatching rewards."""
        if type(data) is not dict or data.keys() != cls.__dataclass_fields__.keys():
            raise ValueError('Invalid story schema')
        obj = cls(**data)
        if (obj.opening not in (None, 'reply', 'listen', 'skip') or obj.power not in (None, 'fan', 'scan')
                or obj.signal not in (None, 'sent', 'skip') or type(obj.crew) is not list or len(obj.crew) != 3
                or type(obj.journal) is not list or len(obj.journal) > 128
                or any(type(s) is not str or len(s) > 256 for s in obj.journal)
                or type(obj.seen) is not list or any(type(k) is not str or k not in STORY_MARKERS for k in obj.seen)
                or len(set(obj.seen)) != len(obj.seen)):
            raise ValueError('Invalid story state')
        flags = [obj.clue, obj.gate_open, obj.ambush, obj.arena, obj.heal_used, obj.block_used, *obj.crew]
        if any(type(flag) is not bool for flag in flags):
            raise ValueError('Invalid story flags')
        if (obj.ambush and not obj.gate_open or obj.heal_used and not (obj.arena and obj.crew[1])
                or obj.block_used and not (obj.arena and obj.crew[2])
                or obj.return_to is not None and (type(obj.return_to) is not int
                    or obj.return_to not in obj.missing or obj.arena)):
            raise ValueError('Invalid story consequences')
        obj.crew, obj.seen, obj.journal = obj.crew.copy(), obj.seen.copy(), obj.journal.copy()
        return obj
