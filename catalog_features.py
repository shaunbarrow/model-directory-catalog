"""Local classification and review suggestions; never removes duplicates."""
import hashlib
import re
import unicodedata
from collections import defaultdict

CATEGORIES = [
 ('pots', 'Pots & planters', r'\b(?:pots?|planters?|flowerpots?|cachepots?|plant holders?)\b'),
 ('vases', 'Vases & urns', r'\b(?:vases?|urns?|vessels?)\b'),
 ('cups', 'Cups & mugs', r'\b(?:cups?|mugs?|goblets?|chalices?|tankards?)\b'),
 ('bowls', 'Bowls & dishes', r'\b(?:bowls?|dishes|dish|trays?|plates?)\b'),
 ('houses', 'Houses & cottages', r'\b(?:houses?|cottages?|huts?|cabins?|castles?|buildings?)\b'),
 ('figures', 'Figures & creatures', r'\b(?:figurines?|statues?|sculptures?|figures?|busts?|dragons?|animals?|cats?|dogs?|owls?|ravens?|medusa|dancers?|fairies|fairy)\b'),
 ('skulls', 'Skulls & gothic', r'\b(?:skulls?|skeletons?|gothic|bones?|ossuary|reaper|memento mori)\b'),
 ('boxes', 'Boxes & storage', r'\b(?:boxes|box|chests?|containers?|organizers?|jewelry|jewellery)\b'),
 ('lamps', 'Lamps & candles', r'\b(?:lamps?|lanterns?|candles?|candleholders?|tealights?|lights?)\b'),
 ('holiday', 'Holiday designs', r'\b(?:christmas|halloween|krampus|yuletide|nutcrackers?|gingerbread|snowman|snowmen|ornaments?|santa|easter)\b')]


def normalized_name(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    text = re.sub(r'[^\w\s]', ' ', text)
    text = re.sub(r'\b(?:the|a|an|designs?|models?|generate|texture|copy|copies)\b', ' ', text)
    return ' '.join(text.split())


def classify(entries):
    groups, parent = defaultdict(list), {}
    def find(ident):
        parent.setdefault(ident, ident)
        while parent[ident] != ident:
            parent[ident] = parent[parent[ident]]
            ident = parent[ident]
        return ident
    for x in entries:
        text = ' '.join(str(x.get(k) or '') for k in ['title', 'prompt', 'name']).casefold()
        x['categories'] = [key for key, _, pattern in CATEGORIES if re.search(pattern, text)] or ['other']
        x.update(name_group=None, exact_group=None, visual_group=None)
        if x['kind'] == 'model':
            for key in {normalized_name(x.get('title') or ''), normalized_name(x.get('prompt') or '')} - {''}:
                groups[key].append(x)
    for rows in groups.values():
        if len(rows) > 1:
            leader = find(rows[0]['id'])
            for x in rows[1:]:
                parent[find(x['id'])] = leader
    counts = defaultdict(int)
    for ident in parent:
        counts[find(ident)] += 1
    for x in entries:
        if x['id'] in parent and counts[find(x['id'])] > 1:
            x['name_group'] = 'N' + find(x['id'])


def visual_groups(signatures):
    """Strict pairwise groups, conservative 64-bit dHash and aspect ratio."""
    groups = []
    for ident, value, ratio in signatures:
        for group in groups:
            if all(.85 <= ratio / other[2] <= 1.18 and bin(value ^ other[1]).count('1') <= 4 for other in group):
                group.append((ident, value, ratio))
                break
        else:
            groups.append([(ident, value, ratio)])
    return {x[0]: 'V' + str(i) for i, group in enumerate(groups) if len(group) > 1 for x in group}
