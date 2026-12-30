-- TEFAS dagilimSiraliGetirT fonKod filtre düzeltmesi sonrası eski hatalı önbelleği temizle
DELETE FROM fundamentals_cache WHERE asset_class = 'TEFAS_FUND';
