"""Layer-aware recognition passes that run BESIDE the P2A engine (recognition.pipeline) and never change its output.

    profiles.py   which CAD layer plays which role (layer_profiles.json; recognition only)
    sheet.py      geometry of one page, by role
    text.py       embedded (SHX) text, valve labels, one-to-one number association
    shapes.py     circles, arcs, boxes, triangles, legend glyph matching
    bodies.py     valve bodies, actuators, relief / multi-way valves
    families.py   piping, instrument and equipment symbols
    catalogue.py  legend families: in the legend / found on the drawing / supported for replacement
    inventory.py  everything combined; command line entry point

Findings are recognition-only. Nothing here is read by ownership, replacement, donor selection or revalidation.
"""
