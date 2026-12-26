"""C1 service: forecast and plan jobs, their storage and the HTTP API.

`pipeline` runs the research code for one issue time, `store` keeps C1's own tables, `jobs` are
the three scheduler entry points, `api` serves them over HTTP and `runner` drives them on the
simulated clock. Nothing here is imported by another component.
"""
