-- The Phase 1 ComfyUI placeholder had no image or qualification and must not
-- appear as a disabled application card in the customer catalog. The new
-- image and video profiles are added only after their signed images and live
-- workflows pass qualification.

UPDATE templates
SET
    active = 0,
    application_browser_mode = 'none',
    application_order = 1000,
    updated_at = strftime('%s','now')
WHERE id = 'comfyui';
