# Quality control

Thresholds are house starting values for HD delivery, not perceptual constants. Record any you relax and why.

## Geometry, on the cut frame pair

- [ ] Position error, after allowing for travel (`expected_offset_px`), at most 1.6 % of the frame diagonal (hero cut: 0.8 %).
- [ ] Size error at most 5 % (hero cut: 2 %).
- [ ] Angle of the matched axis within 3 degrees, where the subject has an axis.
- [ ] Point residual RMS under 2 % of subject size.
- [ ] Edges overlay checked at 100 %: the carried outline is white or closely doubled, not two separate lines.

## Motion

- [ ] `motion.py` passes, or each failure is intentional and written down.
- [ ] The incoming subject is still moving at least 12 frames after a movement or action cut.
- [ ] No repeated or skipped position unless chosen (`--advance`).
- [ ] Camera drift (`camera`) does not reverse across the cut (`motion.py` fails a reversal), and changes speed only on purpose.

## Image

- [ ] Incoming enlargement at most 1.15x native pixels, judged on the actual footage at delivery size.
- [ ] No black or repeated-edge pixels on any incoming frame, including the settle.
- [ ] Grain, sharpness and motion blur comparable on both sides.
- [ ] `delta_L` of the matched form within 5, unless a flash is intended.

## Editorial

- [ ] The reason for the cut fits in one sentence and the viewer can get it without that sentence.
- [ ] Watched three times at speed, with sound, no pausing: the eye does not hunt.
- [ ] Watched on a phone-sized window: the match still reads.
- [ ] Someone who has not seen it can say what carried across.
- [ ] Muted, the cut still makes sense.

## Delivery

- [ ] Out frame and in frame recorded as 0-based frame numbers with the frame rate.
- [ ] The matrix JSON is kept with the project so the transform can be rebuilt on the finishing sources.
- [ ] Frame count of the render equals `out_frame + 1 + (frames in B) - in_frame`.
