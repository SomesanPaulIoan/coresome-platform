-- Phase 7.3 follow-up: a tax policy cannot make checkout live until both
-- providers have been verified for the approved payment/invoice currency.

ALTER TABLE tax_policies ADD COLUMN revolut_currency_ready INTEGER NOT NULL DEFAULT 0;
ALTER TABLE tax_policies ADD COLUMN smartbill_currency_ready INTEGER NOT NULL DEFAULT 0;

UPDATE tax_policies
SET revolut_currency_ready = 1, smartbill_currency_ready = 1
WHERE country_code = 'RO';
