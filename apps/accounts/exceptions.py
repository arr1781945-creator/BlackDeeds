"""Custom exception handler"""
import logging
from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status

logger = logging.getLogger('blackdeeds')


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        logger.exception(f"Unhandled exception in {context.get('view')}: {exc}")
        return Response(
            {'detail': 'An internal server error occurred.', 'code': 'internal_error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
    # Add request path and method to error context
    request = context.get('request')
    if request:
        response.data['path'] = request.path
        response.data['method'] = request.method
    return response
