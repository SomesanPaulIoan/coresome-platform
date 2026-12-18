ALTER TABLE allocations
ADD COLUMN template_qualification_json TEXT NOT NULL DEFAULT '{}';
