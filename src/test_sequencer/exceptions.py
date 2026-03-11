class StopStep(Exception):
    """Fail this step but continue sequence"""

class StopSequence(Exception):
    """Abort the rest of this sequence"""

class EndTest(Exception):
    """Abort entire test"""
