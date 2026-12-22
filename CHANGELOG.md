# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/).

## [1.0.0] - 2026-12-22

### Added

- Similarity solver from bounding boxes or point sets (Umeyama), with optional RANSAC, coverage and upscaling checks, correction splitting and an FFmpeg `perspective` filter string.
- Frame-pair scorer for shape, position, scale and colour.
- Optical-flow continuity checker for travel, expansion and spin.
- Cut-frame search with a cost heat map, on plain backgrounds, from mask folders or by tracking a rough box.
- Onion-skin renderer (edges, blend, difference).
- Aligned-cut renderer with a settle move, a lead-in push on the outgoing shot, and guards against exposed edges and mismatched frame rates.
- Match-pair plan template, schema, validator and sheet renderer with camera-distance calculation.
- Synthetic test-shot generator, three examples, reference notes and tests.
