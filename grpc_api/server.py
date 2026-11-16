from concurrent.futures import ThreadPoolExecutor

import grpc
from openai import (
    APIConnectionError, APIStatusError, APITimeoutError,
    AuthenticationError, OpenAIError, PermissionDeniedError, RateLimitError,
)

from grpc_api import medbrief_pb2, medbrief_pb2_grpc
from scraping.research.analysis import DOCUMENT_TYPES, analyze_document


class MedBriefService(medbrief_pb2_grpc.MedBriefServiceServicer):
    def AnalyzeDocument(self, request, context):
        """Translate the request into the existing document analysis call."""
        if not request.document_text.strip():
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Document text is required.")
        if request.document_type not in DOCUMENT_TYPES:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT,
                          "Document type must be one of: " + ", ".join(DOCUMENT_TYPES))

        # Do not give the external call more time than the client's remaining deadline.
        remaining = context.time_remaining()
        if remaining is not None and remaining <= 0:
            context.abort(grpc.StatusCode.DEADLINE_EXCEEDED, "Request deadline expired.")
        timeout = min(60.0, remaining) if remaining is not None else 60.0

        try:
            result = analyze_document(request.document_text, request.document_type, timeout=timeout)
        except APITimeoutError:
            context.abort(grpc.StatusCode.DEADLINE_EXCEEDED, "OpenAI request timed out.")
        except APIConnectionError:
            context.abort(grpc.StatusCode.UNAVAILABLE, "The OpenAI service could not be reached.")
        except (AuthenticationError, PermissionDeniedError):
            context.abort(grpc.StatusCode.FAILED_PRECONDITION,
                          "Check the server's OpenAI credentials and model access.")
        except RateLimitError:
            context.abort(grpc.StatusCode.RESOURCE_EXHAUSTED,
                          "OpenAI quota or rate limit exceeded.")
        except APIStatusError as error:
            code = grpc.StatusCode.UNAVAILABLE if error.status_code >= 500 else grpc.StatusCode.FAILED_PRECONDITION
            context.abort(code, "OpenAI rejected the request; check service availability and model configuration.")
        except RuntimeError:
            context.abort(grpc.StatusCode.FAILED_PRECONDITION,
                          "Set a valid OPENAI_API_KEY on the server.")
        except (ValueError, OpenAIError):
            context.abort(grpc.StatusCode.INTERNAL, "Document analysis did not produce a valid response.")
        except Exception:
            context.abort(grpc.StatusCode.INTERNAL, "Unexpected document processing failure.")

        return medbrief_pb2.AnalyzeDocumentResponse(
            document_type=result.document_type,
            summary=result.summary,
            missing_fields=result.missing_fields,
        )


def serve() -> None:
    """Run the local development server until Ctrl+C."""
    address = "127.0.0.1:50051"
    with ThreadPoolExecutor(max_workers=4) as executor:
        server = grpc.server(executor)
        medbrief_pb2_grpc.add_MedBriefServiceServicer_to_server(MedBriefService(), server)
        if server.add_insecure_port(address) == 0:
            raise RuntimeError(f"Could not bind gRPC server to {address}.")
        server.start()
        print(f"MedBrief gRPC listening on {address} (local insecure connection).", flush=True)
        try:
            server.wait_for_termination()
        except KeyboardInterrupt:
            print("Stopping MedBrief gRPC server...", flush=True)
        finally:
            server.stop(grace=5).wait()


if __name__ == "__main__":
    serve()
