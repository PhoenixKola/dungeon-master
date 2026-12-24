const STYLE = 'Painterly dark-fantasy game illustration in rich gouache and oil: confident visible brushwork, crisp detail at the focal point and softer edges elsewhere, deep indigo-black shadows, cool silver moonlight, controlled palette with a single accent colour. Prestige modern RPG quality. Absolutely no text, letters, numbers, logos, watermarks, borders or frames.';
const REF = 'Match the painting technique, brushwork, palette discipline and lighting of the reference image exactly; take only its style, not its subject.';
const ACCENT = {
  village: 'warm amber lantern light', forest: 'deep moss green with faint teal mist', moon: 'luminous silver-white moonlight with pale violet',
  caves: 'ember orange firelight', frost: 'glacial cyan', mire: 'sickly witch-light green',
};

// Underground rooms use an interior as style reference, or the outdoor one leaks its moon and mountains into them.
const INDOOR = { dark_tunnel: 'smithy', troll_den: 'smithy', goblin_nest: 'smithy', frostfall_cave: 'frostfall_depths', sunken_crypt: 'watchtower_cellar', crypt_depths: 'watchtower_cellar', ancient_gate: 'watchtower_cellar' };
const ENCLOSED = ' This place is deep underground and completely enclosed by solid rock or masonry on every side and overhead: absolutely no sky, no moon, no clouds, no mountains, no landscape, no openings to the outside; the distance ends in darkness and stone.';
const room = (id, region, subject) => ({
  id: `rooms/${id}`, kind: 'room', ref: INDOOR[id] ? `rooms/${INDOOR[id]}` : id !== 'village_square',
  prompt: `${STYLE} Wide 16:9 landscape environment background for a side-view RPG scene. ${subject}${INDOOR[id] ? ENCLOSED : ''} Accent colour: ${ACCENT[region]}. Composition: eye-level camera; the lower quarter is clear, walkable, readable ground where characters will later stand; strong layered depth with dark framing foreground shapes at the far left and right edges, a detailed midground, and a hazy luminous background. No people, no creatures, no figures at all.`,
});
const monster = (id, subject, size = '') => ({
  id: `monsters/${id}`, kind: 'cutout', ref: true,
  prompt: `${STYLE} Single full-body character sprite for a side-view RPG battle: ${subject} Three-quarter view FACING LEFT, the whole body visible from head to feet with nothing cropped and a small margin on every side, menacing readable silhouette, combat stance. ${size} Cool silver moonlit rim light along the edges so it separates from dark scenes. Isolated on a fully transparent background: no ground, no cast shadow, no scenery, no glow haze around the figure.`,
});
const hero = (id, subject) => ({
  id: `heroes/${id}`, kind: 'cutout', ref: true,
  prompt: `${STYLE} Single full-body hero character sprite for a side-view RPG battle: ${subject} Three-quarter view FACING RIGHT, the whole body and the entire weapon visible with nothing cropped and a small margin on every side, heroic readable silhouette, ready combat stance. Cool silver moonlit rim light along the edges. Isolated on a fully transparent background: no ground, no cast shadow, no scenery.`,
});
const npc = (id, subject) => ({
  id: `npcs/${id}`, kind: 'cutout', ref: true,
  prompt: `${STYLE} Character portrait for RPG dialogue: ${subject} Shown from the top of the head to mid-thigh, three-quarter view, body turned slightly LEFT, looking toward the viewer's left, highly expressive face, beautifully painted hands and costume. Nothing cropped at the head or sides; the lower edge ends cleanly at mid-thigh. Cool silver rim light. Isolated on a fully transparent background: no scenery, no shadow.`,
});
const sheet = (id, cols, rows, names) => ({
  id: `icons/${id}`, kind: 'sheet', cols, rows, names: names.map((n) => n[0]), ref: true,
  prompt: `${STYLE} Item icon sheet for an RPG inventory: a strict, evenly spaced grid of ${cols} columns by ${rows} rows, exactly ${names.length} separate objects, one centred in each cell, each object filling about 75% of its cell with wide empty gaps so no object touches or overlaps a neighbouring cell. Every object is painted at the same scale and lighting, tilted slightly, with bold readable silhouettes and a cool silver rim light. The background must be fully transparent (real alpha channel): no backdrop, no grey, no haze, no gradient, no grid lines, no cell backgrounds, no shadows. In reading order, left to right then top to bottom: ${names.map((n, i) => `${i + 1}) ${n[1]}`).join('; ')}.`,
});

export const ART = [
  room('village_square', 'village', 'A small medieval mountain-valley village square at night under an enormous pale moon with a thin dark crack across it. A dry stone fountain with a moon-crescent carving stands in the midground, crooked timber-framed houses with a few glowing windows, a covered merchant stall glowing warmly to the right, a stone well, wet cobblestones reflecting lantern light, black pine hills and distant jagged mountains behind.'),
  room('merchant_shop', 'village', 'Interior of a cramped, enchanting general shop at night: tall shelves groaning with bottles, rope, maps, lanterns and curios, a long worn counter in the midground, hanging bundles and brass scales, a round leaded window with moonlight at the back, warm candle glow, plank floor.'),
  room('smithy', 'village', 'Interior of a stone smithy: a roaring forge glowing in the midground, great leather bellows, anvil on a stump, racks of swords, axes and armour, chains from soot-black beams, drifting sparks, an open doorway with blue night beyond, soot-black flagstone floor.'),
  room('forest_path', 'forest', 'A path winding between towering bent pines at night, roots twisting across the trail like sleeping snakes, wet moss, ferns, shafts of moonlight through drizzle and mist, a leaning wooden waymarker with no writing.'),
  room('misty_grove', 'forest', 'An ancient grove drowned in rolling fog, colossal gnarled trees with hollow trunks, clusters of softly glowing teal mushrooms at the roots, moonlight diffused through layers of mist, a faint sense of eyes in the deep dark.'),
  room('spider_hollow', 'forest', 'A dead-tree hollow completely draped in rope-thick spider webs, pale egg sacs hanging like dim lanterns, old bones scattered on the ground, moonlight catching the silk strands, sinister funnel web in the background.'),
  room('old_bridge', 'forest', 'A cracked ancient stone and timber bridge spanning a deep narrow ravine at night, seen from its near end so its deck forms the ground, a rusted lever and heavy chains half buried in the woodwork at the right, wind-torn banners, waterfall mist rising from the gorge, cliffs and moon beyond.'),
  room('watchtower_ruins', 'forest', 'A broken leaning watchtower on a windswept hill at night, tumbled masonry, a small bandit camp with a tent, a low campfire and stolen crates in the midground, tattered dark red banner without symbols, valley and forest far below.'),
  room('watchtower_cellar', 'forest', 'A hidden vaulted stone cellar beneath a ruined tower: mouldy crates, a half-rotted open treasure chest, barrels, dust motes in a single shaft of moonlight falling from a broken trapdoor with a ladder, cobwebs, rusty weapon rack.'),
  room('cave_entrance', 'caves', 'A jagged cave mouth opening like jaws in a rocky hillside at night, crude goblin totems and a guttering torch beside it, cold mist breathing out, faint orange glow deep inside, stony ground, pines silhouetted above.'),
  room('dark_tunnel', 'caves', 'Inside a damp narrow rock tunnel that opens to a crossing with several dark passages, abandoned mine timbers, one flickering torch, wet stone reflecting orange light, puddles, stalactites, darkness swallowing the distance.'),
  room('troll_den', 'caves', 'A huge foul cavern lair littered with giant bones, broken shields and rusted weapons, a crude nest of hides, a smouldering ember pit, claw marks on the walls, low orange light from below.'),
  room('goblin_nest', 'caves', 'A cavern goblin war camp: smoking fire pits, crude ragged banners without symbols, bone palisades, scrap armour heaps, and a raised stone throne seat draped in furs in the midground, towering shadows on the cavern walls.'),
  room('ancient_gate', 'moon', 'A colossal circular stone door sealed in an underground hall, etched with moon phases and crescent reliefs, a crescent keyhole in its centre pulsing with silver light, broken statues of hooded priests to either side, polished dark floor reflecting the glow.'),
  room('ancient_chamber', 'moon', 'A vast sacred underground chamber: a single column of moonlight pours through a crack in the high ceiling onto an empty black stone pedestal in the centre midground, circular moon mosaic floor, towering pillars, giant armoured guardian statues in shadow, floating dust and silver motes.'),
  room('abandoned_shrine', 'moon', 'A ruined open-air moon shrine at night: a ring of broken white pillars around a moon-carved altar, dozens of dead candles with a few still lit, ivy, cracked flagstones, pale moonlight like mist, violet flowers.'),
  room('moonwell', 'moon', 'A perfectly still circular pool in a serene forest clearing, mirroring an enormous full moon and stars, ringed with ancient white stones and silver-leaved trees, luminous white flowers, floating motes of light, untouched and holy, mossy bank in front.'),
  room('frostfall_cave', 'frost', 'An ice cave: sheets of blue translucent ice climbing the walls, frozen waterfall, long icicles, a frozen traveller\'s abandoned pack and lantern, drifting frost breath, snow-dusted icy floor.'),
  room('frostfall_depths', 'frost', 'A glittering cathedral-like vault of ice deep underground, colossal ice columns, an enormous frozen dais in the background with cyan light burning within the ice, crystal clusters, aurora-like refractions, mirror-smooth ice floor.'),
  room('blighted_marsh', 'mire', 'A swamp at night: dead trees rising from black water like drowned hands, pale green will-o-wisp lights between reeds, rotting boardwalk and muddy bank in front, fog, a weak moon behind cloud.'),
  room('drowned_causeway', 'mire', 'The broken spine of an ancient stone causeway marching into a black flooded swamp, sunken pillars and toppled statues of kings, wide wet flagstones in front, green lights beneath the water, a distant half-sunken barrow silhouette.'),
  room('witch_hut', 'mire', 'A crooked witch hut on stilts above a bog, single window glowing witch-light green, bundles of herbs, bones and charms swaying from the eaves, a bubbling cauldron on a wooden platform, twisted trees, fireflies.'),
  room('sunken_crypt', 'mire', 'A half-flooded burial hall: water sheeting down carved walls, rows of open stone coffins, tilted lids, rusted candelabra with green flames, arches receding into darkness, shallow reflective water over flagstones.'),
  room('crypt_depths', 'mire', 'The deepest royal tomb, flooded: an empty black stone throne on steps rising from dark water in the background, drowned banners, colossal pillars carved as mourning figures, green ghostly light from below, coins and rusted crowns beneath shallow water.'),

  monster('goblin', 'a wiry hunched goblin scavenger in a patched dark red hood and scrap leather, long nose, torn ears, jagged knife.'),
  monster('wolf', 'a gaunt dire wolf, winter-thin, scarred, hackles raised, teeth bared, pale eyes, on all four legs mid-prowl.'),
  monster('cave_bat', 'a monstrous cave bat in flight with ragged leathery wings fully spread, oversized fangs, tiny ember eyes.'),
  monster('skeleton', 'a skeletal old soldier in corroded mail and a dented kettle helm with a notched sword and splintered round shield, cold blue pinpoints in its eye sockets.'),
  monster('shadow_spider', 'a huge black spider with smoke-like shadow curling from its long legs, glistening violet eyes, dripping venom fangs, front legs raised.'),
  monster('goblin_chief', 'a massive brutal goblin warlord in looted plate and wolf furs, crown of bent blades, great cleaver over one shoulder, a silver crescent-shaped key hanging on a chain at his chest.'),
  monster('cave_troll', 'an enormous stooped cave troll with stone-grey hide, moss and scars, tusks, tiny eyes, dragging a tree-trunk club bound with iron.'),
  monster('moon_guardian', 'a colossal ancient guardian of cracked pale stone and living moonlight, crescent halo behind its head, faceless priest mask, molten silver light in the cracks, giant crescent glaive.'),
  monster('giant_rat', 'a dog-sized diseased giant rat, patchy fur, yellow incisors, naked tail, red-rimmed eyes, on all fours, hissing.'),
  monster('bandit_thug', 'a burly human bandit in a dark hooded coat, half-mask scarf and studded leather, spiked club in one hand and short blade in the other.'),
  monster('frost_wraith', 'a floating frozen spirit of a lost traveller, tattered frost-rimed cloak fading to ice mist at the bottom, hollow cyan eyes, long icicle fingers reaching.'),
  monster('frost_warden', 'a towering armoured warden made of glacier ice and black iron, antlered helm, cyan core burning in its chest, massive ice hammer.'),
  monster('bog_lurker', 'a hulking swamp creature of mud, roots and drowned bones, reeds growing from its shoulders, gaping mouth, one long dripping arm raised.'),
  monster('marsh_wisp', 'a will-o-wisp spirit: a small screaming skull-like face inside a compact burning orb of pale green ghost fire with trailing flame tendrils, crisp edges.'),
  monster('crypt_shade', 'a mourning shade in a drowned burial shroud, long black hair floating as if underwater, veiled face, elongated spectral fingers, body fading to dark tatters.'),
  monster('drowned_king', 'Vorlag, a colossal drowned undead king in barnacled black royal armour, rusted crown, kelp and torn velvet cape, glowing green eyes, black coral scepter raised.'),
  monster('moon_warden', 'an undead temple knight in tarnished silver robes and plate, smooth silver moon mask, slender lance of solid moonlight, floating hem.'),

  hero('warrior', 'a battle-worn human warrior in dark steel plate and an indigo cloak, short-cropped hair, kite shield with a crescent emblem on the far arm, longsword held forward.'),
  hero('rogue', 'a lithe human rogue in layered black and teal leathers, deep hood, half cape, twin curved daggers, coiled low stance.'),
  hero('mage', 'a human mage in midnight-violet robes with silver thread, high collar, long tied hair, gnarled staff with a floating crystal held forward, other hand gathering violet light.'),
  hero('titan', 'the Bulwark Titan, a transformed warrior: gigantic living armour of golden-veined stone, blazing amber eyes, molten gold cracks, tower shield fused to one arm and greatsword of stone.'),
  hero('nightblade', 'the Nightblade, a transformed rogue: a figure woven of living shadow and mint-green starlight, mask with glowing eyes, cloak dissolving into raven-like shards, twin spectral blades.'),
  hero('archmage', 'the Archmage Ascendant, a transformed mage: levitating figure in radiant violet and white robes, luminous tattoos, hair streaming upward as light, ring of orbiting crystal shards, staff of pure arcane light.'),

  npc('elder', 'Elder Rowan, a frail dignified village elder about eighty years old, weathered dark skin, long white braids, heavy wool shawl, carved walking staff, worried kind eyes.'),
  npc('merchant', 'Mira the merchant, a shrewd woman in her forties with a knowing smile, auburn hair pinned up, plum and gold layered dress with many pouches, holding a coin between two fingers.'),
  npc('blacksmith', 'Bram the smith, a huge barrel-chested bearded man, soot-streaked, leather apron, rolled sleeves, burn-scarred forearms, hammer resting on his shoulder, gruff warm expression.'),
  npc('priest', 'Priest Halden, a gaunt middle-aged moon priest with shaved head, silver-white layered vestments, crescent pendant, holding a single lit candle, sorrowful devout gaze.'),
  npc('hermit', 'The Hermit, an ageless ancient man with long silver beard and hair, simple moss-grey robes, pale luminous eyes, a serene half-smile, water droplets of light in his open palm.'),
  npc('bandit', 'Captain Vex, a dashing dangerous bandit captain in their thirties, scar through one brow, predator\'s grin, dark crimson coat with fur collar, gloved hand extended, rapier hilt at hip.'),
  npc('grissel', 'Grissel the bog witch, a gleeful crooked old witch with greenish pallor, wild grey hair threaded with feathers and bones, layered moss-green rags and charms, long fingers steepled, mischievous eyes.'),

  sheet('weapons', 4, 3, [
    ['iron_sword', 'a plain iron longsword'], ['steel_blade', 'an elegant polished steel longsword with blue grip'], ['shadow_dagger', 'a black-bladed dagger with violet sheen'], ['arcane_staff', 'a short gnarled staff topped with a violet crystal'],
    ['moon_blade', 'a radiant pale silver moonlight sword with crescent guard'], ['war_axe', 'a heavy double-bitted war axe'], ['frost_brand', 'an icy cyan rimed sword'], ['assassins_kiss', 'a needle-thin red-hilted stiletto'],
    ['venom_blade', 'a wavy dagger dripping green venom'], ['royal_scepter', 'a black coral royal scepter with green gem'], ['throwing_knife', 'a small balanced throwing knife'], ['smoke_bomb', 'a round dark smoke bomb with a short fuse'],
  ]),
  sheet('gear', 4, 4, [
    ['leather_armor', 'a leather cuirass'], ['chain_mail', 'a chain mail shirt'], ['shadow_cloak', 'a hooded black cloak'], ['plate_armor', 'a full steel breastplate with pauldrons'],
    ['mage_robe', 'a violet robe with silver thread'], ['mirewalkers', 'a pair of waxed green swamp boots'], ['moon_ring', 'a silver ring with a moonstone'], ['ring_of_vigor', 'a thick warm copper ring with red gem'],
    ['band_of_focus', 'a thin platinum band with a blue spark'], ['sanctified_band', 'a glowing silver circlet'], ['lucky_charm', 'a four-leaf clover charm on a cord'], ['chain_charm', 'a heavy chain-linked sigil medallion'],
    ['guardian_amulet', 'an ancient stone amulet with a glowing silver eye'], ['witch_charm', 'a knot of bone, feather and green thread'], ['rusted_crown', 'a rusted barnacled crown'], ['moon_key', 'a silver crescent-shaped key'],
  ]),
  sheet('supplies', 4, 4, [
    ['potion', 'a small red potion vial'], ['greater_potion', 'a large ornate crimson flask'], ['mana_tonic', 'a small blue potion vial'], ['greater_mana_tonic', 'a large ornate sapphire flask'],
    ['elixir', 'a swirling purple elixir bottle'], ['antidote', 'a slim green bottle with wax seal'], ['venom_vial', 'a skull-stoppered vial of acid-green venom'], ['fire_bomb', 'a clay flask with burning rag'],
    ['forest_herb', 'a tied bundle of green herbs'], ['witchbloom', 'a luminous green-white marsh flower'], ['wolf_pelt', 'a rolled grey wolf pelt'], ['goblin_ear', 'a pointed green ear on a string'],
    ['frost_essence', 'a floating shard of glowing cyan ice'], ['old_map', 'a rolled aged parchment map with ribbon'], ['moon_relic', 'a radiant silver moon orb held in a crescent setting'], ['gold', 'a small pile of gold coins'],
  ]),
  sheet('skills', 5, 4, [
    ['attack', 'a slashing sword with a silver arc trail'], ['defend', 'a raised steel shield'], ['shield_wall', 'three overlapping golden shields'], ['cleave', 'a wide golden crescent blade sweep'], ['shield_bash', 'a shield striking with an impact burst'],
    ['second_wind', 'a glowing golden heart with wind swirls'], ['backstab', 'a dagger piercing downward through violet shadow'], ['venom_strike', 'a blade coated in dripping green venom'], ['vanish', 'an empty hood dissolving in violet smoke'], ['fan_of_knives', 'five throwing knives spread as a fan'],
    ['arcane_focus', 'a violet eye inside a rune-less magic circle'], ['firebolt', 'a comet of fire'], ['heal', 'two cupped hands of golden light'], ['chain_lightning', 'a branching blue-white lightning bolt'], ['ignite', 'a single tall burning flame'],
    ['frost_shard', 'a sharp cyan ice shard'], ['life_drain', 'a dark crimson heart with streams of blood-light'], ['arcane_barrier', 'a translucent violet magic dome'], ['transform', 'a cracked full moon bursting with silver light'], ['flee', 'a winged leather boot'],
  ]),

  { id: 'ui/title', kind: 'room', ref: true, prompt: `${STYLE} Epic cinematic 16:9 title-screen key art: a lone cloaked traveller with a sword, seen small from behind, standing on a rocky ledge at the lower left, looking out over a vast night valley: a tiny amber-lit village, black pine forest, a broken watchtower, icy peaks at left, a green glowing marsh at right, all beneath a colossal cracked silver moon shedding fragments of light. The centre and right sky stay relatively calm and dark for a title to be placed over. Accent colour: silver moonlight with tiny amber windows.` },
  { id: 'ui/map', kind: 'room', ref: true, prompt: `${STYLE} Top-down illustrated fantasy map of one valley, 16:9, painted on aged dark indigo-stained parchment with silver ink and muted gouache washes, like an antique cartographer's masterpiece. Layout, important: a small village at the lower centre; pine forest filling the centre; a stone-tower hill at right of centre; rocky cave hills across the upper right; icy blue mountains at the upper left; a ruined pillar shrine and round moon pool at the lower left-centre; a dark green swamp with a sunken barrow along the far left lower side; a ravine between village and shrine. Soft vignette to near-black at the edges. No paths drawn, no compass, no labels, no text, no icons, no creatures.` },
];
