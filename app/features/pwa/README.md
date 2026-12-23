# app/features/pwa
Aplicația instalabilă „Scan Prod”: manifest, service worker și pagina „fără conexiune”.
Codul rutelor e în `app/routes/pwa.py`; specificația, în `docs/project/Specificatie_design_mobil_tableta.md` §9.
Rutele sunt publice (în `OPEN_EXACT_PATHS`, `app/utils/auth.py`): nu conțin date, doar resurse de instalare.
