-- Imported templates have explicit IDs; advance the sequence before new inserts.
SELECT setval('public.templates_id_seq',
              GREATEST((SELECT COALESCE(MAX(id), 0) FROM public.templates), 1),
              true);
