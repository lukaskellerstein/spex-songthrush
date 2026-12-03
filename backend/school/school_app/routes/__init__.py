from . import family, office, public, teacher

routers = [public.router, family.router, teacher.router, office.router]
