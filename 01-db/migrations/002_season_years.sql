-- public.seasons.start_year / end_year were stored as two digits (25, 26).

update public.seasons set start_year = 2000 + start_year where start_year < 100;
update public.seasons set end_year = 2000 + end_year where end_year < 100;
