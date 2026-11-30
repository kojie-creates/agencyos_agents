"""Local graded proof harness for the InDA pilot (WQ-PILOT-14).

Generation / enforcement / review as three separate modules touching three
separate SQLite stores. The enforcement bridge (run.py) cannot reach the
answer key — independence is a file and signature boundary, not a promise.
"""
