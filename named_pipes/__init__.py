# Define the shared address and message limit for the Windows named pipe.
# The MedBrief coursework client and server use the same settings.

PIPE_ADDRESS = r"\\.\pipe\medbrief_lab_check"
MAX_MESSAGE_BYTES = 8192
