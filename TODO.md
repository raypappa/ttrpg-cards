# TODO

## Spell cards

- The overall card background should be #f2ebd9
- all boarders should be #3bafb1
- square boarder 3.75px wide
- centered title in black
- thin line
- small grid table
  - A1: casting time(#3bafb1). new line. {casting_time}(black)
  - B1: range(#3bafb1). new line. {range}(black)
  - A2: components(#3bafb1). new line. {components}(black)
  - B2: duration(#3bafb1). new line. {duration}(black)
- thick border with the material components in it.
- spell description.
- in the bottom border left aligned is the spell level and school ex: 1st level Abjuration
- bottom border should be 20px

```
________________________________
| Casting Time |     Range     |
|    1 action  |     60ft      |
|--------------+---------------|
| Components   |   Duration    |
|     V,S      | instantaneous |
--------------------------------
```

## Always use multi card layout

MTG will have 8 cards. 3x5 will have 4 cards. If there are more than that split to multiple pages. If there are less than that, still keep the correct size for print type, but leave the other remaining areas blank.

## After generating tex files render to pdf

Render files to pdf using rvid.tex-runner library.

## Add plus signs for cutting guidance

Add a small amount of padding and plus signs at the intersection to provide cutting guidance.

## Feat cards

Add templates for printing feats on mtg and 3x5 cards.

- Feats should have the title left aligned on a rounded light purple background.
- The overall card background should be #f2ebd9
- square black border 3.75px wide

## Racial features

Add templates for printing racial features on mtg and 3x5 cards.

- feature name should be in the top with a rounded light green background.
- The overall card background should be #f2ebd9
- square black border 3.75px wide
- race should be in the bottom with a rounded light green background.

## Class features

Add templates for printing class features on mtg and 3x5 cards.

- feature name should be in the top with a rounded light blue background.
- The overall card background should be #f2ebd9
- square black border 3.75px wide
- race should be in the bottom with a rounded light blue background.
