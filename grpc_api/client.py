import argparse
import math
import sys

import grpc

from grpc_api import medbrief_pb2, medbrief_pb2_grpc


def analyze_document(document_text: str, document_type: str, *, timeout: float = 70.0):
    """Call the server through its generated stub, then close the channel."""
    with grpc.insecure_channel("127.0.0.1:50051") as channel:
        stub = medbrief_pb2_grpc.MedBriefServiceStub(channel)
        request = medbrief_pb2.AnalyzeDocumentRequest(
            document_text=document_text, document_type=document_type,
        )
        return stub.AnalyzeDocument(request, timeout=timeout)


def main() -> int:
    """Read CLI input and display a real RPC response or its error status."""
    parser = argparse.ArgumentParser(description="Analyze synthetic document text through MedBrief gRPC.")
    parser.add_argument("--text", required=True, help="Synthetic document text to analyze.")
    parser.add_argument("--document-type", required=True, help="Laboratory report, Discharge summary, or Referral.")
    parser.add_argument("--timeout", type=float, default=70.0, help="RPC deadline in seconds (default: 70).")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a positive finite number.")

    try:
        result = analyze_document(args.text, args.document_type, timeout=args.timeout)
    except grpc.RpcError as error:
        print(f"gRPC {error.code().name}: {error.details()}", file=sys.stderr)
        return 1

    print(f"Document type: {result.document_type}")
    print(f"Summary: {result.summary}")
    print("Missing fields:")
    for field in result.missing_fields:
        print(f"- {field}")
    if not result.missing_fields:
        print("- None")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
