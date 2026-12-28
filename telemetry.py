"""Read Xray's cumulative counters over a private, reusable Unix channel."""
from functools import lru_cache
import json
import sys
import subprocess

try:
    # Ubuntu 22.04's Python 3.10 distribution stack can block on the first
    # Unix-channel call, before the RPC deadline. Keep its bounded CLI path.
    if sys.version_info < (3, 11):
        raise ImportError
    import grpc
    from google.protobuf import descriptor_pb2, message_factory
except ImportError:
    grpc = None


@lru_cache(maxsize=1)
def response_class():
    # Wire-compatible subset of Xray app/stats/command/command.proto.
    # Use the distro protobuf implementation, with no build-time compiler.
    schema = descriptor_pb2.FileDescriptorProto(name='nodal_stats.proto', syntax='proto3')
    field = descriptor_pb2.FieldDescriptorProto
    stat = schema.message_type.add(name='Stat')
    stat.field.add(name='name', number=1, type=field.TYPE_STRING, label=field.LABEL_OPTIONAL)
    stat.field.add(name='value', number=2, type=field.TYPE_INT64, label=field.LABEL_OPTIONAL)
    response = schema.message_type.add(name='QueryStatsResponse')
    response.field.add(name='stat', number=1, type=field.TYPE_MESSAGE, type_name='.Stat',
                       label=field.LABEL_REPEATED)
    return message_factory.GetMessages([schema])['QueryStatsResponse']


class Counters:
    def __init__(self, binary, address):
        self.binary = binary
        self.address = address
        self.previous = {}
        self.channel = None
        self.backend = 'cli'

    def close(self):
        if self.channel is not None:
            self.channel.close()
            self.channel = None
        self.previous.clear()

    def read(self):
        if grpc is not None:
            if self.channel is None:
                decode = response_class().FromString
                self.channel = grpc.insecure_channel(self.address, options=(
                    ('grpc.enable_http_proxy', 0), ('grpc.max_receive_message_length', 32*1024*1024)))
                self.query = self.channel.unary_unary('/xray.app.stats.command.StatsService/QueryStats',
                                                     response_deserializer=decode)
            try:
                # Empty QueryStatsRequest reads all counters without resetting.
                # Retrying a failed read therefore cannot discard a sample.
                reply = self.query(b'', timeout=1, wait_for_ready=True)
                self.backend = 'grpc'
                return {item.name: item.value for item in reply.stat}
            except grpc.RpcError:
                pass
        result = subprocess.run([self.binary, 'api', 'statsquery', '--server='+self.address,
                                 '-timeout', '1'], capture_output=True, timeout=3, check=True)
        self.backend = 'cli'
        return {item['name']: int(item.get('value', 0)) for item in json.loads(result.stdout).get('stat', [])}

    def sample(self):
        current = self.read()
        changes = []
        for name, value in current.items():
            previous = self.previous.get(name, 0)
            delta = value - previous if value >= previous else value
            if delta:
                changes.append(dict(name=name, value=delta))
        self.previous = current
        return changes
