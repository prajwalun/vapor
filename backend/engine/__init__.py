"""
Vapor Engine Module

Core engine components for the Digital Apprenticeship Factory.
Contains the Apprentice (Student) and Teacher (Oracle) agents.
"""

from engine.apprentice import Apprentice, ApprenticeConfig
from engine.teacher import Teacher, TeacherConfig

__all__ = [
    "Apprentice",
    "ApprenticeConfig",
    "Teacher",
    "TeacherConfig",
]
