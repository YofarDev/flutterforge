import 'package:flutter_test/flutter_test.dart';
import 'package:fpdart/fpdart.dart';
import 'package:mocktail/mocktail.dart';
import 'package:my_flutter_app/core/models/failure.dart';
import 'package:my_flutter_app/features/home/data/datasources/home_remote_datasource.dart';
import 'package:my_flutter_app/features/home/data/models/home_data_dto.dart';
import 'package:my_flutter_app/features/home/data/repositories/home_repository_impl.dart';
import 'package:my_flutter_app/features/home/domain/models/home_data.dart';

class MockHomeRemoteDataSource extends Mock implements IHomeRemoteDataSource {}

void main() {
  late HomeRepository repository;
  late MockHomeRemoteDataSource mockDataSource;

  setUpAll(() {
    registerFallbackValue(
      HomeDataDto(welcomeMessage: 'test', lastUpdated: '2024-01-01'),
    );
  });

  setUp(() {
    mockDataSource = MockHomeRemoteDataSource();
    repository = HomeRepository(mockDataSource);
  });

  group('HomeRepository', () {
    group('getHomeData', () {
      // Mapping and classification live elsewhere: the exception mapper test
      // pins error categories, and home_flow_test.dart feeds a real DTO with a
      // malformed date through this repository to prove it catches
      // conversion errors.
      test('maps the DTO to the full domain model', () async {
        when(() => mockDataSource.getHomeData()).thenAnswer(
          (_) async => const HomeDataDto(
            welcomeMessage: 'Hello World',
            lastUpdated: '2024-06-15T12:30:00.000',
          ),
        );

        final Either<Failure, HomeData> result = await repository.getHomeData();

        expect(
          result,
          Right<Failure, HomeData>(
            HomeData(
              welcomeMessage: 'Hello World',
              lastUpdated: DateTime(2024, 6, 15, 12, 30),
            ),
          ),
        );
      });
    });
  });
}
